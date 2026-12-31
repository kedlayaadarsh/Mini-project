import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

from sqlalchemy.exc import IntegrityError

from app.models import PatientProfile, User
from app.services.patient_service import ensure_self_patient_profile


class EnsureSelfPatientProfileTests(unittest.TestCase):
    def setUp(self):
        self.db = MagicMock()
        self.user = User(
            id=uuid4(),
            email="owner@example.test",
            display_name="Account Owner",
            password_hash="unused",
            is_active=True,
        )

    def test_creates_profile_from_supported_account_information(self):
        self.db.scalar.return_value = None

        profile = ensure_self_patient_profile(self.db, self.user)

        self.assertEqual(profile.display_name, "Account Owner")
        self.assertEqual(profile.relationship_label, "self")
        self.assertIsNone(profile.date_of_birth)
        self.assertIs(profile.owner, self.user)
        self.db.commit.assert_called_once_with()
        self.db.refresh.assert_called_once_with(profile)

    def test_uses_safe_fallback_when_account_has_no_display_name(self):
        self.user.display_name = None
        self.db.scalar.return_value = None

        profile = ensure_self_patient_profile(self.db, self.user)

        self.assertEqual(profile.display_name, "My profile")
        self.assertIsNone(profile.date_of_birth)

    def test_existing_self_profile_is_reused_without_writing(self):
        profile = PatientProfile(
            id=uuid4(),
            owner_user_id=self.user.id,
            display_name="Account Owner",
            relationship_label="self",
        )
        self.db.scalar.return_value = profile

        result = ensure_self_patient_profile(self.db, self.user)

        self.assertIs(result, profile)
        self.db.add.assert_not_called()
        self.db.commit.assert_not_called()

    def test_concurrent_creation_conflict_reloads_the_winning_profile(self):
        existing = PatientProfile(
            id=uuid4(),
            owner_user_id=self.user.id,
            display_name="Account Owner",
            relationship_label="self",
        )
        self.db.scalar.side_effect = [None, existing]
        driver_error = SimpleNamespace(
            sqlstate="23505",
            diag=SimpleNamespace(constraint_name="uq_patient_profiles_self_owner"),
        )
        self.db.commit.side_effect = IntegrityError("insert", {}, driver_error)

        result = ensure_self_patient_profile(self.db, self.user)

        self.assertIs(result, existing)
        self.db.rollback.assert_called_once_with()
        self.assertEqual(self.db.scalar.call_count, 2)

    def test_unrelated_integrity_error_is_rolled_back_and_reraised(self):
        driver_error = SimpleNamespace(
            sqlstate="23505",
            diag=SimpleNamespace(constraint_name="unrelated_constraint"),
        )
        error = IntegrityError("insert", {}, driver_error)
        self.db.scalar.return_value = None
        self.db.commit.side_effect = error

        with self.assertRaises(IntegrityError) as raised:
            ensure_self_patient_profile(self.db, self.user)

        self.assertIs(raised.exception, error)
        self.db.rollback.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
