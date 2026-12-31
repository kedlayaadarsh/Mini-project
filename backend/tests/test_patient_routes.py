import unittest
from datetime import date, datetime, timezone
from unittest.mock import MagicMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user
from app.api.routes import patients as patient_routes
from app.database.session import get_db
from app.main import app
from app.models import PatientProfile, User


class PatientRouteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.owner = User(id=uuid4(), email="owner@example.com", password_hash="not-used", is_active=True)
        self.db = MagicMock()
        app.dependency_overrides[get_db] = lambda: self.db
        app.dependency_overrides[get_current_user] = lambda: self.owner
        self.client = TestClient(app)

    def tearDown(self) -> None:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)
        self.client.close()

    def make_profile(self, *, owner_id=None, name="Patient One") -> PatientProfile:
        return PatientProfile(
            id=uuid4(),
            owner_user_id=owner_id or self.owner.id,
            display_name=name,
            date_of_birth=date(2000, 1, 2),
            relationship_label="self",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

    def test_successful_profile_creation(self) -> None:
        profile = self.make_profile()
        with patch.object(patient_routes, "create_patient_profile", return_value=profile) as create:
            response = self.client.post(
                "/api/patients",
                json={"display_name": "Patient One", "date_of_birth": "2000-01-02", "relationship_label": "self"},
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["display_name"], "Patient One")
        create.assert_called_once()
        self.assertEqual(create.call_args.args[1], self.owner.id)

    def test_successful_profile_listing(self) -> None:
        profile = self.make_profile()
        with patch.object(patient_routes, "list_patient_profiles", return_value=[profile]) as listing:
            response = self.client.get("/api/patients")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 1)
        listing.assert_called_once_with(self.db, self.owner.id)

    def test_successful_single_profile_retrieval(self) -> None:
        profile = self.make_profile()
        with patch.object(patient_routes, "get_patient_profile", return_value=profile) as get_profile:
            response = self.client.get(f"/api/patients/{profile.id}")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["id"], str(profile.id))
        self.assertEqual(get_profile.call_args.args[1], self.owner.id)

    def test_successful_profile_update(self) -> None:
        profile = self.make_profile(name="Updated")
        with patch.object(patient_routes, "update_patient_profile", return_value=profile) as update:
            response = self.client.patch(f"/api/patients/{profile.id}", json={"display_name": "Updated"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["display_name"], "Updated")
        self.assertEqual(update.call_args.args[1], self.owner.id)

    def test_whitespace_only_display_name_on_create_returns_422(self) -> None:
        response = self.client.post("/api/patients", json={"display_name": "   "})

        self.assertEqual(response.status_code, 422)

    def test_whitespace_only_display_name_on_update_returns_422(self) -> None:
        response = self.client.patch(f"/api/patients/{uuid4()}", json={"display_name": "   "})

        self.assertEqual(response.status_code, 422)

    def test_empty_patch_returns_422(self) -> None:
        response = self.client.patch(f"/api/patients/{uuid4()}", json={})

        self.assertEqual(response.status_code, 422)

    def test_patch_can_clear_optional_fields(self) -> None:
        profile = self.make_profile()
        profile.date_of_birth = None
        profile.relationship_label = None
        with patch.object(patient_routes, "update_patient_profile", return_value=profile) as update:
            response = self.client.patch(
                f"/api/patients/{profile.id}",
                json={"date_of_birth": None, "relationship_label": None},
            )

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["date_of_birth"])
        self.assertIsNone(response.json()["relationship_label"])
        self.assertEqual(update.call_args.args[3].model_dump(exclude_unset=True), {"date_of_birth": None, "relationship_label": None})

    def test_successful_profile_deletion(self) -> None:
        profile_id = uuid4()
        with patch.object(patient_routes, "delete_patient_profile", return_value=True) as delete:
            response = self.client.delete(f"/api/patients/{profile_id}")

        self.assertEqual(response.status_code, 204)
        delete.assert_called_once_with(self.db, self.owner.id, profile_id)

    def test_missing_authentication_returns_401(self) -> None:
        app.dependency_overrides.pop(get_current_user, None)
        response = self.client.get("/api/patients")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers["www-authenticate"], "Bearer")

    def test_invalid_uuid_returns_422(self) -> None:
        response = self.client.get("/api/patients/not-a-uuid")

        self.assertEqual(response.status_code, 422)

    def test_nonexistent_profile_returns_404(self) -> None:
        with patch.object(patient_routes, "get_patient_profile", return_value=None):
            response = self.client.get(f"/api/patients/{uuid4()}")

        self.assertEqual(response.status_code, 404)

    def test_user_a_cannot_retrieve_user_b_profile(self) -> None:
        user_b_profile_id = uuid4()
        with patch.object(patient_routes, "get_patient_profile", return_value=None) as get_profile:
            response = self.client.get(f"/api/patients/{user_b_profile_id}")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(get_profile.call_args.args[1], self.owner.id)

    def test_user_a_cannot_update_user_b_profile(self) -> None:
        profile_id = uuid4()
        with patch.object(patient_routes, "update_patient_profile", return_value=None) as update:
            response = self.client.patch(f"/api/patients/{profile_id}", json={"display_name": "Changed"})

        self.assertEqual(response.status_code, 404)
        self.assertEqual(update.call_args.args[1], self.owner.id)

    def test_user_a_cannot_delete_user_b_profile(self) -> None:
        profile_id = uuid4()
        with patch.object(patient_routes, "delete_patient_profile", return_value=False) as delete:
            response = self.client.delete(f"/api/patients/{profile_id}")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(delete.call_args.args[1], self.owner.id)

    def test_client_cannot_assign_profile_to_another_owner(self) -> None:
        response = self.client.post(
            "/api/patients",
            json={"display_name": "Patient One", "owner_user_id": str(uuid4())},
        )

        self.assertEqual(response.status_code, 422)

    def test_invalid_profile_input_returns_422(self) -> None:
        response = self.client.post("/api/patients", json={"display_name": ""})

        self.assertEqual(response.status_code, 422)

    def test_response_does_not_expose_internal_owner_field(self) -> None:
        profile = self.make_profile()
        with patch.object(patient_routes, "get_patient_profile", return_value=profile):
            response = self.client.get(f"/api/patients/{profile.id}")

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("owner_user_id", response.json())
