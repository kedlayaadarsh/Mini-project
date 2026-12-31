import unittest
from datetime import date
from unittest.mock import MagicMock
from uuid import uuid4

from app.models import PatientProfile
from app.schemas.patient import PatientProfileCreate, PatientProfileUpdate
from app.services.patient_service import (
    create_patient_profile,
    delete_patient_profile,
    get_patient_profile,
    list_patient_profiles,
    update_patient_profile,
)


class PatientServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db = MagicMock()
        self.owner_id = uuid4()
        self.profile_id = uuid4()

    def test_create_sets_authenticated_owner_and_commits(self) -> None:
        data = PatientProfileCreate(display_name="Patient", date_of_birth=date(2000, 1, 2))
        self.db.refresh.side_effect = lambda profile: setattr(profile, "id", self.profile_id)

        profile = create_patient_profile(self.db, self.owner_id, data)

        self.assertEqual(profile.owner_user_id, self.owner_id)
        self.assertEqual(profile.display_name, "Patient")
        self.db.commit.assert_called_once_with()
        self.db.refresh.assert_called_once_with(profile)

    def test_list_scopes_query_to_owner(self) -> None:
        profiles = [PatientProfile(id=self.profile_id, owner_user_id=self.owner_id, display_name="Patient")]
        self.db.scalars.return_value.all.return_value = profiles

        result = list_patient_profiles(self.db, self.owner_id)

        self.assertEqual(result, profiles)
        sql = str(self.db.scalars.call_args.args[0])
        self.assertIn("patient_profiles.owner_user_id", sql)

    def test_get_scopes_query_to_profile_and_owner(self) -> None:
        profile = PatientProfile(id=self.profile_id, owner_user_id=self.owner_id, display_name="Patient")
        self.db.scalar.return_value = profile

        result = get_patient_profile(self.db, self.owner_id, self.profile_id)

        self.assertIs(result, profile)
        params = self.db.scalar.call_args.args[0].compile().params.values()
        self.assertIn(self.owner_id, params)
        self.assertIn(self.profile_id, params)

    def test_update_does_not_write_when_not_owned(self) -> None:
        self.db.scalar.return_value = None

        result = update_patient_profile(
            self.db,
            self.owner_id,
            self.profile_id,
            PatientProfileUpdate(display_name="Changed"),
        )

        self.assertIsNone(result)
        self.db.commit.assert_not_called()

    def test_update_changes_only_supplied_fields(self) -> None:
        profile = PatientProfile(id=self.profile_id, owner_user_id=self.owner_id, display_name="Before")
        self.db.scalar.return_value = profile

        result = update_patient_profile(
            self.db,
            self.owner_id,
            self.profile_id,
            PatientProfileUpdate(relationship_label="child"),
        )

        self.assertEqual(result.display_name, "Before")
        self.assertEqual(result.relationship_label, "child")
        self.db.commit.assert_called_once_with()

    def test_create_commit_failure_rolls_back(self) -> None:
        self.db.commit.side_effect = RuntimeError("commit failed")

        with self.assertRaisesRegex(RuntimeError, "commit failed"):
            create_patient_profile(
                self.db,
                self.owner_id,
                PatientProfileCreate(display_name="Patient"),
            )

        self.db.rollback.assert_called_once_with()

    def test_update_commit_failure_rolls_back(self) -> None:
        self.db.scalar.return_value = PatientProfile(
            id=self.profile_id, owner_user_id=self.owner_id, display_name="Patient"
        )
        self.db.commit.side_effect = RuntimeError("commit failed")

        with self.assertRaisesRegex(RuntimeError, "commit failed"):
            update_patient_profile(
                self.db,
                self.owner_id,
                self.profile_id,
                PatientProfileUpdate(display_name="Updated"),
            )

        self.db.rollback.assert_called_once_with()

    def test_delete_commit_failure_rolls_back(self) -> None:
        self.db.scalar.return_value = PatientProfile(
            id=self.profile_id, owner_user_id=self.owner_id, display_name="Patient"
        )
        self.db.commit.side_effect = RuntimeError("commit failed")

        with self.assertRaisesRegex(RuntimeError, "commit failed"):
            delete_patient_profile(self.db, self.owner_id, self.profile_id)

        self.db.rollback.assert_called_once_with()

    def test_update_lookup_uses_profile_and_owner_ids(self) -> None:
        profile = PatientProfile(id=self.profile_id, owner_user_id=self.owner_id, display_name="Patient")
        self.db.scalar.return_value = profile

        update_patient_profile(
            self.db,
            self.owner_id,
            self.profile_id,
            PatientProfileUpdate(display_name="Updated"),
        )

        params = self.db.scalar.call_args.args[0].compile().params.values()
        self.assertIn(self.profile_id, params)
        self.assertIn(self.owner_id, params)

    def test_delete_lookup_uses_profile_and_owner_ids(self) -> None:
        profile = PatientProfile(id=self.profile_id, owner_user_id=self.owner_id, display_name="Patient")
        self.db.scalar.return_value = profile

        self.assertTrue(delete_patient_profile(self.db, self.owner_id, self.profile_id))

        params = self.db.scalar.call_args.args[0].compile().params.values()
        self.assertIn(self.profile_id, params)
        self.assertIn(self.owner_id, params)

    def test_delete_returns_false_for_unowned_profile(self) -> None:
        self.db.scalar.return_value = None

        result = delete_patient_profile(self.db, self.owner_id, self.profile_id)

        self.assertFalse(result)
        self.db.delete.assert_not_called()
        self.db.commit.assert_not_called()
