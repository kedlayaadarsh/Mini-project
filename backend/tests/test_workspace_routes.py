"""Workspace route tests use mocked services and never connect to PostgreSQL."""

import unittest
from datetime import date, datetime, time, timezone, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.api.dependencies import get_current_user
from app.database.session import get_db
from app.main import app
from app.models import User
from app.services.appointment_service import AppointmentNotFoundError


class WorkspaceRouteTests(unittest.TestCase):
    def setUp(self):
        self.owner = User(id=uuid4(), email="owner@example.com", display_name="Owner", password_hash="not-returned", is_active=True, created_at=datetime.now(timezone.utc))
        self.db = MagicMock()
        app.dependency_overrides[get_db] = lambda: self.db
        app.dependency_overrides[get_current_user] = lambda: self.owner
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)
        self.client.close()

    def test_appointment_create_uses_authenticated_owner_and_safe_response(self):
        from app.api.routes import appointments
        appointment = {
            "id": str(uuid4()), "facility_name": "Clinic", "doctor_name": None,
            "appointment_date": (date.today() + timedelta(days=2)).isoformat(),
            "appointment_time": "10:00:00", "address": None, "visit_purpose": None,
            "notes": None, "status": "scheduled", "reminder_enabled": False,
            "created_at": datetime.now(timezone.utc).isoformat(), "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        with patch.object(appointments, "create_appointment", return_value=appointment) as create:
            response = self.client.post("/api/appointments", json={"facility_name": "Clinic", "appointment_date": appointment["appointment_date"], "appointment_time": "10:00", "reminder_enabled": False})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(create.call_args.args[1], self.owner.id)
        self.assertNotIn("user_id", response.json())

    def test_appointment_missing_or_non_owned_is_404(self):
        from app.api.routes import appointments
        appointment_id = uuid4()
        with patch.object(appointments, "get_appointment", return_value=None) as get:
            response = self.client.get(f"/api/appointments/{appointment_id}")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(get.call_args.args[1], self.owner.id)

    def test_document_upload_uses_authenticated_owner_and_never_returns_storage_key(self):
        from app.api.routes import documents
        profile_id = uuid4()
        document = {
            "id": str(uuid4()), "patient_profile_id": str(profile_id), "appointment_id": None,
            "document_type": "lab_report", "title": "Bloodwork", "facility_name": None,
            "visit_date": None, "original_filename": "result.pdf", "media_type": "application/pdf",
            "byte_size": 64, "processing_status": "uploaded", "verification_status": "pending",
            "created_at": datetime.now(timezone.utc).isoformat(), "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        with patch.object(documents, "create_document", return_value=document) as create:
            response = self.client.post("/api/documents", data={"patient_profile_id": str(profile_id), "document_type": "lab_report", "title": "Bloodwork"}, files={"file": ("result.pdf", b"synthetic", "application/pdf")})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(create.call_args.args[1], self.owner.id)
        self.assertNotIn("storage_key", response.json())
        self.assertNotIn("storage_path", response.json())

    def test_document_cross_owner_lookup_returns_404(self):
        from app.api.routes import documents
        document_id = uuid4()
        with patch.object(documents, "get_document", return_value=None) as get:
            response = self.client.get(f"/api/documents/{document_id}")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(get.call_args.args[1], self.owner.id)

    def test_reminders_endpoint_returns_only_service_safe_response(self):
        from app.api.routes import reminders
        with patch.object(reminders, "list_reminders", return_value=[]) as list_owned:
            response = self.client.get("/api/reminders")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])
        list_owned.assert_called_once_with(self.db, self.owner.id)

    def test_profile_patch_updates_only_supported_profile_fields(self):
        from app.api.routes import profile
        self.owner.created_at = datetime.now(timezone.utc)
        self.db.commit.return_value = None
        self.db.refresh.side_effect = lambda value: None
        patient = SimpleNamespace(id=uuid4(), display_name="Owner", date_of_birth=None, relationship_label="self")
        with patch.object(profile, "ensure_self_patient_profile", return_value=patient):
            response = self.client.patch("/api/profile", json={"display_name": "Updated", "date_of_birth": "1990-01-02"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["display_name"], "Updated")
        self.assertNotIn("password_hash", response.json())

    def test_health_record_route_is_owner_scoped_and_paginates(self):
        from app.api.routes import health_records
        with patch.object(health_records, "list_health_records", return_value=[]) as listing:
            response = self.client.get("/api/health-records?limit=10&offset=5&record_type=appointment")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(listing.call_args.args[:2], (self.db, self.owner.id))
        self.assertEqual(listing.call_args.kwargs["limit"], 10)
        self.assertEqual(listing.call_args.kwargs["offset"], 5)

    def test_nearby_provider_missing_configuration_is_clear(self):
        from app.api.routes import nearby
        with patch.object(nearby.settings, "google_places_api_key", None):
            response = self.client.get("/api/nearby-healthcare?q=Boston&category=clinic")
            manual = self.client.get("/api/nearby-healthcare/resolve-location?query=Boston")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"], "Nearby healthcare search is not configured")
        self.assertEqual(manual.status_code, 503)
        self.assertEqual(manual.json()["detail"], "Nearby healthcare search is not configured")

    def test_nearby_provider_results_are_normalized_from_actual_provider_payload(self):
        from app.api.routes import nearby

        class FakeResponse:
            is_error = False
            def json(self):
                return {"places": [{
                    "id": "provider-place-id", "displayName": {"text": "Clinic"},
                    "formattedAddress": "1 Main Street", "location": {"latitude": 40.0, "longitude": -70.0},
                    "rating": 4.5, "internationalPhoneNumber": "+1 555 0100", "googleMapsUri": "https://maps.google.test/place",
                }]}

        class FakeClient:
            def __init__(self, **kwargs):
                self.request = None
            async def __aenter__(self):
                return self
            async def __aexit__(self, *args):
                return None
            async def post(self, url, *, json, headers):
                self.request = (url, json, headers)
                return FakeResponse()

        client = FakeClient()
        with patch.object(nearby.settings, "google_places_api_key", SecretStr("test-only-placeholder")), patch.object(nearby.httpx, "AsyncClient", return_value=client):
            response = self.client.get("/api/nearby-healthcare?q=Boston&category=clinic&latitude=40&longitude=-70")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]["place_id"], "provider-place-id")
        self.assertEqual(response.json()[0]["distance_meters"], 0)
        self.assertEqual(client.request[1]["includedType"], "medical_clinic")
        self.assertTrue(client.request[1]["strictTypeFiltering"])
        self.assertEqual(client.request[1]["locationBias"]["circle"]["center"], {"latitude": 40.0, "longitude": -70.0})
        self.assertEqual(client.request[1]["locationBias"]["circle"]["radius"], 10_000.0)

    def test_nearby_rejects_invalid_or_partial_coordinates(self):
        from app.api.routes import nearby
        with patch.object(nearby.settings, "google_places_api_key", SecretStr("test-only-placeholder")):
            partial = self.client.get("/api/nearby-healthcare?q=hospitals&latitude=40")
            invalid = self.client.get("/api/nearby-healthcare?q=hospitals&latitude=91&longitude=-70")
        self.assertEqual(partial.status_code, 422)
        self.assertEqual(invalid.status_code, 422)

    def test_manual_location_is_resolved_on_server_without_exposing_provider_details(self):
        from app.api.routes import nearby

        class FakeResponse:
            is_error = False
            def json(self):
                return {"status": "OK", "results": [{
                    "formatted_address": "Boston, MA, USA",
                    "geometry": {"location": {"lat": 42.3601, "lng": -71.0589}},
                }]}

        class FakeClient:
            def __init__(self, **kwargs): self.request = None
            async def __aenter__(self): return self
            async def __aexit__(self, *args): return None
            async def get(self, url, *, params):
                self.request = (url, params)
                return FakeResponse()

        client = FakeClient()
        with patch.object(nearby.settings, "google_places_api_key", SecretStr("test-only-placeholder")), patch.object(nearby.httpx, "AsyncClient", return_value=client):
            response = self.client.get("/api/nearby-healthcare/resolve-location?query=Boston")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"formatted_address": "Boston, MA, USA", "latitude": 42.3601, "longitude": -71.0589})
        self.assertEqual(client.request[1]["address"], "Boston")
        self.assertNotIn("key", response.json())

    def test_manual_location_no_results_and_provider_errors_are_safe(self):
        from app.api.routes import nearby

        class FakeResponse:
            is_error = False
            def __init__(self, status): self.status = status
            def json(self): return {"status": self.status, "error_message": "private provider diagnostic"}

        class FakeClient:
            def __init__(self, **kwargs): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *args): return None
            async def get(self, url, *, params): return FakeResponse("ZERO_RESULTS" if params["address"] == "nowhere" else "REQUEST_DENIED")

        with patch.object(nearby.settings, "google_places_api_key", SecretStr("test-only-placeholder")), patch.object(nearby.httpx, "AsyncClient", FakeClient):
            missing = self.client.get("/api/nearby-healthcare/resolve-location?query=nowhere")
            provider_error = self.client.get("/api/nearby-healthcare/resolve-location?query=Boston")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.json()["detail"], "No matching location was found")
        self.assertEqual(provider_error.status_code, 502)
        self.assertEqual(provider_error.json()["detail"], "Location lookup is temporarily unavailable")
        self.assertNotIn("private provider diagnostic", provider_error.text)

    def test_new_workspace_routes_require_authentication(self):
        app.dependency_overrides.pop(get_current_user, None)
        try:
            response = self.client.get("/api/appointments")
            nearby = self.client.get("/api/nearby-healthcare?q=hospitals&latitude=40&longitude=-70")
            location = self.client.get("/api/nearby-healthcare/resolve-location?query=Boston")
        finally:
            app.dependency_overrides[get_current_user] = lambda: self.owner
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers["www-authenticate"], "Bearer")
        self.assertEqual(nearby.status_code, 401)
        self.assertEqual(location.status_code, 401)
