from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
from uuid import uuid4

import unittest
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user
from app.database.session import get_db
from app.main import app
from app.models import PrescriptionMedicine, User
from app.services.medicine_extraction_service import MedicineExtractionNotFoundError
from app.services.prescription_medicine_service import MedicineConfirmationDuplicateError


class MedicineExtractionRouteTests(unittest.TestCase):
    def setUp(self):
        self.user = User(id=uuid4(), email="owner@example.test", password_hash="unused", is_active=True)
        self.db = MagicMock()
        app.dependency_overrides[get_db] = lambda: self.db
        app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)
        self.client.close()

    def test_returns_unverified_structured_candidates(self):
        prescription_id = uuid4()
        payload = {
            "prescription_id": prescription_id,
            "extraction_status": "completed",
            "candidates": [{
                "line_number": 3,
                "source_text": "Aspirin 100 mg daily",
                "medicine_name": "Aspirin",
                "strength": "100 mg",
                "dosage": None,
                "frequency": "daily",
                "duration": None,
                "route": None,
                "additional_instructions": None,
                "uncertain_fields": ["dosage", "duration", "route"],
                "medicine_match": {"status": "unmatched", "candidates": [], "confirmed": False},
                "candidate_status": "extracted",
                "review_required": True,
                "verified": False,
            }],
            "verified": False,
        }
        with patch(
            "app.api.routes.prescriptions.extract_prescription_medicines",
            return_value=payload,
        ) as extract:
            response = self.client.post(f"/api/prescriptions/{prescription_id}/medicine-extraction")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertFalse(body["verified"])
        self.assertEqual(body["candidates"][0]["line_number"], 3)
        self.assertFalse(body["candidates"][0]["verified"])
        self.assertNotIn("confidence", body["candidates"][0])
        self.assertNotIn("password_hash", response.text)
        extract.assert_called_once_with(self.db, self.user.id, prescription_id)

    def test_get_candidates_endpoint_is_available_and_owned(self):
        prescription_id = uuid4()
        payload = {
            "prescription_id": prescription_id,
            "extraction_status": "completed",
            "candidates": [{
                "line_number": 4,
                "source_text": "Aspirin 81 mg",
                "medicine_name": "Aspirin",
                "strength": "81 mg",
                "dosage": None,
                "frequency": None,
                "duration": None,
                "route": None,
                "additional_instructions": None,
                "uncertain_fields": [],
                "medicine_match": {"status": "unmatched", "candidates": [], "confirmed": False},
                "candidate_status": "extracted",
                "review_required": False,
                "verified": False,
            }],
            "verified": False,
        }
        with patch(
            "app.api.routes.prescriptions.extract_prescription_medicines",
            return_value=payload,
        ) as extract:
            response = self.client.get(f"/api/prescriptions/{prescription_id}/medicine-extraction")

        self.assertEqual(response.status_code, 200)
        self.assertIn("original prescription", response.json()["review_notice"])
        self.assertEqual(response.json()["candidates"][0]["line_number"], 4)
        extract.assert_called_once_with(self.db, self.user.id, prescription_id)

    def test_explicit_confirmation_endpoint_returns_safe_verified_record(self):
        prescription_id = uuid4()
        now = datetime.now(timezone.utc)
        record = PrescriptionMedicine(
            id=uuid4(),
            prescription_id=prescription_id,
            patient_profile_id=uuid4(),
            line_number=1,
            verified_medicine_name="Corrected medicine",
            verified_strength="10 mg",
            verification_status="verified",
            verified_at=now,
        )
        body = {
            "confirmations": [{
                "candidate_index": 0,
                "line_number": 1,
                "confirmed": True,
                "medicine_name": "Corrected medicine",
                "strength": "10 mg",
            }]
        }
        with patch(
            "app.api.routes.prescriptions.confirm_prescription_medicines",
            return_value=[record],
        ) as confirm:
            response = self.client.post(
                f"/api/prescriptions/{prescription_id}/medicine-confirmations",
                json=body,
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["medicines"][0]["verified_medicine_name"], "Corrected medicine")
        self.assertTrue(response.json()["verified"])
        self.assertIn("original prescription", response.json()["review_notice"])
        self.assertNotIn("storage_key", response.text)
        confirm.assert_called_once()

    def test_confirmation_requires_explicit_true_and_rejects_duplicate_line_numbers(self):
        prescription_id = uuid4()
        false_confirmation = self.client.post(
            f"/api/prescriptions/{prescription_id}/medicine-confirmations",
            json={"confirmations": [{
                "candidate_index": 0,
                "line_number": 1,
                "confirmed": False,
                "medicine_name": "Name",
            }]},
        )
        duplicate_lines = self.client.post(
            f"/api/prescriptions/{prescription_id}/medicine-confirmations",
            json={"confirmations": [
                {"candidate_index": 0, "line_number": 1, "confirmed": True, "medicine_name": "A"},
                {"candidate_index": 1, "line_number": 1, "confirmed": True, "medicine_name": "B"},
            ]},
        )

        self.assertEqual(false_confirmation.status_code, 422)
        self.assertEqual(duplicate_lines.status_code, 422)

    def test_confirmation_rejects_client_supplied_ownership_fields(self):
        response = self.client.post(
            f"/api/prescriptions/{uuid4()}/medicine-confirmations",
            json={"confirmations": [{
                "candidate_index": 0,
                "line_number": 1,
                "confirmed": True,
                "medicine_name": "Name",
                "owner_user_id": str(uuid4()),
                "patient_profile_id": str(uuid4()),
            }]},
        )

        self.assertEqual(response.status_code, 422)

    def test_duplicate_confirmation_returns_conflict(self):
        with patch(
            "app.api.routes.prescriptions.confirm_prescription_medicines",
            side_effect=MedicineConfirmationDuplicateError(),
        ):
            response = self.client.post(
                f"/api/prescriptions/{uuid4()}/medicine-confirmations",
                json={"confirmations": [{
                    "candidate_index": 0,
                    "line_number": 1,
                    "confirmed": True,
                    "medicine_name": "Name",
                }]},
            )

        self.assertEqual(response.status_code, 409)

    def test_confirmation_requires_authentication(self):
        app.dependency_overrides.pop(get_current_user, None)

        response = self.client.post(
            f"/api/prescriptions/{uuid4()}/medicine-confirmations",
            json={"confirmations": [{
                "candidate_index": 0,
                "line_number": 1,
                "confirmed": True,
                "medicine_name": "Name",
            }]},
        )

        self.assertEqual(response.status_code, 401)

    def test_non_owned_or_missing_prescription_returns_404(self):
        with patch(
            "app.api.routes.prescriptions.extract_prescription_medicines",
            side_effect=MedicineExtractionNotFoundError(),
        ):
            response = self.client.post(f"/api/prescriptions/{uuid4()}/medicine-extraction")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"], "Prescription not found")

    def test_missing_authentication_returns_401(self):
        app.dependency_overrides.pop(get_current_user, None)

        response = self.client.post(f"/api/prescriptions/{uuid4()}/medicine-extraction")

        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
