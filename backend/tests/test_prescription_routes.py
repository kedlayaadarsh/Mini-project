import io
import asyncio
import os
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import unquote
from unittest.mock import MagicMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfWriter
from sqlalchemy.exc import SQLAlchemyError
from starlette.datastructures import UploadFile as StarletteUploadFile

from app.api.dependencies import get_current_user
from app.api.routes import prescriptions as prescription_routes
from app.database.session import get_db
from app.main import app
from app.models import HealthcareDocument, Prescription, User
from app.services import prescription_service
from app.services.prescription_ocr_service import (
    PrescriptionOCRFailure,
    PrescriptionOCREngineUnavailableError,
    PrescriptionOCRNotFoundError,
    PrescriptionOCRResult,
    PrescriptionOCRUnsupportedDocumentError,
)


def make_png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (2, 2), color=(20, 40, 60)).save(buffer, format="PNG")
    return buffer.getvalue()


def make_pdf() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


class PrescriptionRouteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.owner = User(id=uuid4(), email="owner@example.com", password_hash="unused", is_active=True)
        self.profile_id = uuid4()
        self.db = MagicMock()
        self.db.scalar.return_value = self.profile_id
        self.temp_dir = tempfile.TemporaryDirectory()
        self.storage_dir = Path(self.temp_dir.name) / "private"
        self.storage_patch = patch.object(prescription_service, "DEFAULT_STORAGE_DIR", self.storage_dir)
        self.storage_patch.start()
        app.dependency_overrides[get_db] = lambda: self.db
        app.dependency_overrides[get_current_user] = lambda: self.owner
        self.client = TestClient(app)
        self.png_content = make_png()
        self.pdf_content = make_pdf()

    def make_prescription(self, *, documents=None) -> Prescription:
        now = datetime.now(timezone.utc)
        record = Prescription(
            id=uuid4(),
            patient_profile_id=self.profile_id,
            prescriber_name="Clinic provider",
            issued_on=date(2026, 1, 2),
            verification_status="pending",
            created_at=now,
            updated_at=now,
        )
        record.documents = documents or []
        return record

    def make_document(self, *, storage_key=None) -> HealthcareDocument:
        return HealthcareDocument(
            id=uuid4(),
            patient_profile_id=self.profile_id,
            document_type="prescription",
            storage_key=storage_key or f"{uuid4().hex}.pdf",
            original_filename="original prescription.pdf",
            media_type="application/pdf",
            byte_size=123,
            processing_status="uploaded",
            verification_status="pending",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

    def tearDown(self) -> None:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)
        self.client.close()
        self.storage_patch.stop()
        self.temp_dir.cleanup()

    def post(self, filename: str, content: bytes, *, profile_id=None, mime="application/octet-stream"):
        return self.client.post(
            "/api/prescriptions",
            data={"patient_profile_id": str(profile_id or self.profile_id)},
            files={"file": (filename, content, mime)},
        )

    def test_successful_image_upload_returns_safe_metadata_and_closes_file(self) -> None:
        original_read = StarletteUploadFile.read
        original_close = StarletteUploadFile.close
        read_sizes = []
        closed_uploads = []

        async def tracked_read(upload, size=-1):
            read_sizes.append(size)
            return await original_read(upload, size)

        async def tracked_close(upload):
            closed_uploads.append(upload)
            await original_close(upload)

        with (
            patch.object(StarletteUploadFile, "read", tracked_read),
            patch.object(StarletteUploadFile, "close", tracked_close),
        ):
            response = self.post("patient.png", self.png_content, mime="text/plain")

        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(body["patient_profile_id"], str(self.profile_id))
        self.assertEqual(body["media_type"], "image/png")
        self.assertNotIn("storage_key", body)
        self.assertNotIn("storage_path", body)
        self.assertNotIn("password_hash", body)
        self.assertEqual(read_sizes, [prescription_service.MAX_UPLOAD_SIZE_BYTES + 1])
        self.assertTrue(closed_uploads)

    def test_successful_pdf_upload(self) -> None:
        response = self.post("prescription.pdf", self.pdf_content, mime="image/png")

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["media_type"], "application/pdf")

    def test_missing_authentication_returns_401(self) -> None:
        app.dependency_overrides.pop(get_current_user, None)

        response = self.post("prescription.pdf", self.pdf_content)

        self.assertEqual(response.status_code, 401)

    def test_non_owned_and_nonexistent_profiles_return_404(self) -> None:
        self.db.scalar.return_value = None

        response = self.post("prescription.pdf", self.pdf_content)

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"], "Patient profile not found")

    def test_invalid_profile_id_returns_422(self) -> None:
        response = self.client.post(
            "/api/prescriptions",
            data={"patient_profile_id": "not-a-uuid"},
            files={"file": ("prescription.pdf", self.pdf_content, "application/pdf")},
        )

        self.assertEqual(response.status_code, 422)

    def test_empty_file_returns_400_and_is_closed(self) -> None:
        original_close = StarletteUploadFile.close
        closed_uploads = []

        async def tracked_close(upload):
            closed_uploads.append(upload)
            await original_close(upload)

        with patch.object(StarletteUploadFile, "close", tracked_close):
            response = self.post("empty.pdf", b"")

        self.assertEqual(response.status_code, 400)
        self.assertTrue(closed_uploads)

    def test_unsupported_extension_returns_415(self) -> None:
        response = self.post("payload.exe", b"MZ" + b"0" * 20)

        self.assertEqual(response.status_code, 415)

    def test_invalid_content_returns_400(self) -> None:
        response = self.post("fake.png", b"not an image")

        self.assertEqual(response.status_code, 400)

    def test_file_over_size_limit_returns_413_and_is_closed(self) -> None:
        original_close = StarletteUploadFile.close
        closed_uploads = []

        async def tracked_close(upload):
            closed_uploads.append(upload)
            await original_close(upload)

        with patch.object(StarletteUploadFile, "close", tracked_close):
            response = self.post(
                "large.pdf",
                b"x" * (prescription_service.MAX_UPLOAD_SIZE_BYTES + 1),
            )

        self.assertEqual(response.status_code, 413)
        self.assertTrue(closed_uploads)
        self.db.add.assert_not_called()

    def test_storage_write_failure_returns_generic_500(self) -> None:
        with patch.object(
            prescription_service,
            "_write_private_file",
            side_effect=prescription_service.UploadStorageError("Private file storage failed"),
        ):
            response = self.post("prescription.pdf", self.pdf_content)

        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json(), {"detail": "Internal server error"})

    def test_database_commit_failure_returns_generic_500_and_cleans_file(self) -> None:
        self.db.commit.side_effect = SQLAlchemyError("private SQL detail")

        response = self.post("prescription.pdf", self.pdf_content)

        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json(), {"detail": "Internal server error"})
        self.assertNotIn("private SQL detail", response.text)
        self.assertEqual(list(self.storage_dir.iterdir()), [])
        self.db.rollback.assert_called_once_with()

    def test_health_endpoint_remains_registered(self) -> None:
        response = self.client.get("/api/health")

        self.assertIn(response.status_code, (200, 503))

    def test_listing_returns_only_safe_owned_prescription_metadata(self) -> None:
        document = self.make_document()
        record = self.make_prescription(documents=[document])
        with patch.object(prescription_routes, "list_prescriptions", return_value=[record]) as listing:
            response = self.client.get("/api/prescriptions?limit=5&offset=10")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 1)
        body = response.json()[0]
        self.assertEqual(body["id"], str(record.id))
        self.assertEqual(body["documents"][0]["id"], str(document.id))
        self.assertNotIn("storage_key", response.text)
        self.assertNotIn(str(self.storage_dir), response.text)
        listing.assert_called_once_with(self.db, self.owner.id, limit=5, offset=10)

    def test_empty_prescription_listing_returns_empty_list(self) -> None:
        with patch.object(prescription_routes, "list_prescriptions", return_value=[]):
            response = self.client.get("/api/prescriptions")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_owned_prescription_metadata_retrieval(self) -> None:
        record = self.make_prescription(documents=[self.make_document()])
        with patch.object(prescription_routes, "get_prescription", return_value=record) as get_record:
            response = self.client.get(f"/api/prescriptions/{record.id}")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["id"], str(record.id))
        self.assertEqual(len(response.json()["documents"]), 1)
        self.assertNotIn("storage_key", response.text)
        get_record.assert_called_once_with(self.db, self.owner.id, record.id)

    def test_nonexistent_and_non_owned_prescriptions_return_404(self) -> None:
        prescription_id = uuid4()
        with patch.object(prescription_routes, "get_prescription", return_value=None) as get_record:
            response = self.client.get(f"/api/prescriptions/{prescription_id}")

        self.assertEqual(response.status_code, 404)
        get_record.assert_called_once_with(self.db, self.owner.id, prescription_id)

    def test_original_document_access_returns_attachment_without_path_leak(self) -> None:
        prescription_id = uuid4()
        self.storage_dir.mkdir()
        document = self.make_document()
        file_path = self.storage_dir / document.storage_key
        file_path.write_bytes(self.pdf_content)
        original_fdopen = os.fdopen
        opened_handles = []

        def tracked_fdopen(descriptor, mode, *, closefd=True):
            handle = original_fdopen(descriptor, mode, closefd=closefd)
            opened_handles.append(handle)
            return handle

        with (
            patch.object(prescription_service, "DEFAULT_STORAGE_DIR", self.storage_dir),
            patch.object(prescription_routes, "get_prescription_document", return_value=document) as get_document,
            patch.object(prescription_routes.os, "fdopen", tracked_fdopen),
        ):
            response = self.client.get(f"/api/prescriptions/{prescription_id}/document")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, self.pdf_content)
        self.assertEqual(response.headers["content-type"], "application/pdf")
        self.assertIn("attachment", response.headers["content-disposition"])
        self.assertIn("original prescription.pdf", unquote(response.headers["content-disposition"]))
        self.assertNotIn(str(self.storage_dir), str(response.headers))
        self.assertNotIn(document.storage_key, response.headers["content-disposition"])
        self.assertTrue(opened_handles[0].closed)
        get_document.assert_called_once_with(self.db, self.owner.id, prescription_id)

    def test_descriptor_is_closed_when_streaming_is_interrupted(self) -> None:
        from app.api.routes.prescriptions import _DescriptorStreamingResponse

        self.storage_dir.mkdir()
        stored = self.storage_dir / f"{uuid4().hex}.pdf"
        stored.write_bytes(self.pdf_content)
        descriptor = os.open(stored, os.O_RDONLY)
        response = _DescriptorStreamingResponse(
            descriptor,
            size=len(self.pdf_content),
            media_type="application/pdf",
            filename="original.pdf",
        )

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            if message["type"] == "http.response.body" and message.get("body"):
                raise RuntimeError("client disconnected")

        scope = {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.4"},
            "http_version": "1.1",
            "method": "GET",
            "path": "/download",
            "raw_path": b"/download",
            "query_string": b"",
            "headers": [],
            "scheme": "http",
            "server": ("testserver", 80),
            "client": ("testclient", 50000),
            "root_path": "",
        }
        with self.assertRaisesRegex(RuntimeError, "client disconnected"):
            asyncio.run(response(scope, receive, send))

        self.assertTrue(response.file_handle.closed)

    def test_missing_file_returns_404(self) -> None:
        document = self.make_document(storage_key="missing.pdf")
        with (
            patch.object(prescription_service, "DEFAULT_STORAGE_DIR", self.storage_dir),
            patch.object(prescription_routes, "get_prescription_document", return_value=document),
        ):
            response = self.client.get(f"/api/prescriptions/{uuid4()}/document")

        self.assertEqual(response.status_code, 404)

    def test_missing_associated_document_and_unauthorized_document_return_404(self) -> None:
        with patch.object(prescription_routes, "get_prescription_document", return_value=None) as get_document:
            response = self.client.get(f"/api/prescriptions/{uuid4()}/document")

        self.assertEqual(response.status_code, 404)
        get_document.assert_called_once()
        self.assertEqual(get_document.call_args.args[1], self.owner.id)

    def test_document_path_traversal_is_rejected(self) -> None:
        document = self.make_document(storage_key="../outside.pdf")
        with (
            patch.object(prescription_service, "DEFAULT_STORAGE_DIR", self.storage_dir),
            patch.object(prescription_routes, "get_prescription_document", return_value=document),
        ):
            response = self.client.get(f"/api/prescriptions/{uuid4()}/document")

        self.assertEqual(response.status_code, 404)

    def test_document_symlink_escape_is_rejected(self) -> None:
        self.storage_dir.mkdir()
        outside = Path(self.temp_dir.name) / "private-outside.pdf"
        outside.write_bytes(b"not for this user")
        storage_key = f"{uuid4().hex}.pdf"
        (self.storage_dir / storage_key).symlink_to(outside)
        document = self.make_document(storage_key=storage_key)
        with (
            patch.object(prescription_service, "DEFAULT_STORAGE_DIR", self.storage_dir),
            patch.object(prescription_routes, "get_prescription_document", return_value=document),
        ):
            response = self.client.get(f"/api/prescriptions/{uuid4()}/document")

        self.assertEqual(response.status_code, 404)

    def test_missing_authentication_returns_401_for_retrieval(self) -> None:
        app.dependency_overrides.pop(get_current_user, None)

        response = self.client.get("/api/prescriptions")

        self.assertEqual(response.status_code, 401)

    def test_database_error_returns_generic_500(self) -> None:
        with patch.object(
            prescription_routes,
            "list_prescriptions",
            side_effect=SQLAlchemyError("private database detail"),
        ):
            response = self.client.get("/api/prescriptions")

        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json(), {"detail": "Internal server error"})
        self.assertNotIn("private database detail", response.text)

    def test_ocr_endpoint_returns_raw_unverified_text_for_owned_prescription(self) -> None:
        prescription_id = uuid4()
        result = PrescriptionOCRResult(
            prescription_id=prescription_id,
            extracted_text="raw handwritten text",
            processing_status="processed",
        )
        with patch.object(prescription_routes, "process_prescription_ocr", return_value=result) as process:
            response = self.client.post(f"/api/prescriptions/{prescription_id}/ocr")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "prescription_id": str(prescription_id),
                "extracted_text": "raw handwritten text",
                "processing_status": "processed",
                "line_count": 0,
                "segmentation_status": "segmented",
                "verified": False,
            },
        )
        process.assert_called_once_with(
            self.db,
            self.owner.id,
            prescription_id,
            mode="printed",
            language="eng+fra",
        )

    def test_ocr_endpoint_returns_404_for_missing_or_non_owned_prescription(self) -> None:
        with patch.object(
            prescription_routes,
            "process_prescription_ocr",
            side_effect=PrescriptionOCRNotFoundError("not found"),
        ):
            response = self.client.post(f"/api/prescriptions/{uuid4()}/ocr")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"], "Prescription document not found")

    def test_ocr_endpoint_keeps_pdf_handling_separate(self) -> None:
        with patch.object(
            prescription_routes,
            "process_prescription_ocr",
            side_effect=PrescriptionOCRUnsupportedDocumentError("PDF OCR processing is not supported"),
        ):
            response = self.client.post(f"/api/prescriptions/{uuid4()}/ocr")

        self.assertEqual(response.status_code, 415)
        self.assertIn("PDF", response.json()["detail"])

    def test_ocr_endpoint_handles_model_failure_without_internal_details(self) -> None:
        with patch.object(
            prescription_routes,
            "process_prescription_ocr",
            side_effect=PrescriptionOCRFailure("private model detail"),
        ):
            response = self.client.post(f"/api/prescriptions/{uuid4()}/ocr")

        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json(), {"detail": "OCR processing failed"})
        self.assertNotIn("private model detail", response.text)

    def test_ocr_endpoint_reports_unavailable_selected_engine_without_fallback(self) -> None:
        with patch.object(
            prescription_routes,
            "process_prescription_ocr",
            side_effect=PrescriptionOCREngineUnavailableError("private engine details"),
        ) as process:
            response = self.client.post(f"/api/prescriptions/{uuid4()}/ocr?mode=printed&language=fra")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"detail": "The selected OCR engine or language data is unavailable"})
        self.assertNotIn("private engine details", response.text)
        self.assertEqual(process.call_args.kwargs, {"mode": "printed", "language": "fra"})

    def test_ocr_endpoint_rejects_unsupported_language(self) -> None:
        response = self.client.post(f"/api/prescriptions/{uuid4()}/ocr?mode=printed&language=spa")

        self.assertEqual(response.status_code, 422)

    def test_ocr_endpoint_requires_authentication(self) -> None:
        app.dependency_overrides.pop(get_current_user, None)

        response = self.client.post(f"/api/prescriptions/{uuid4()}/ocr")

        self.assertEqual(response.status_code, 401)

    def test_manual_medicine_confirmation_uses_existing_endpoint(self) -> None:
        prescription_id = uuid4()
        now = datetime.now(timezone.utc)
        saved = SimpleNamespace(
            id=uuid4(),
            line_number=3,
            medicine_id=None,
            verified_medicine_name="User-entered medicine",
            verified_dosage_form=None,
            verified_strength="User-entered strength",
            verified_dosage=None,
            verified_frequency=None,
            verified_duration=None,
            verified_route=None,
            verified_additional_instructions=None,
            verification_status="verified",
            verified_at=now,
        )
        with patch.object(
            prescription_routes,
            "confirm_prescription_medicines",
            return_value=[saved],
        ) as confirm:
            response = self.client.post(
                f"/api/prescriptions/{prescription_id}/medicine-confirmations",
                json={
                    "confirmations": [
                        {
                            "candidate_index": 0,
                            "line_number": 3,
                            "confirmed": True,
                            "manual_entry": True,
                            "medicine_name": "User-entered medicine",
                            "strength": "User-entered strength",
                        }
                    ]
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["medicines"][0]["verified_medicine_name"], "User-entered medicine")
        submitted = confirm.call_args.args[3][0]
        self.assertTrue(submitted.manual_entry)
        self.assertEqual(submitted.line_number, 3)

    def test_medicine_information_endpoint_is_authenticated_and_ownership_scoped(self) -> None:
        prescription_id = uuid4()
        medicine_id = uuid4()
        sourced = {
            "medicine_id": medicine_id,
            "status": "found",
            "generic_name": "Synthetic medicine",
            "brand_names": [],
            "dosage_form": None,
            "route": None,
            "category": None,
            "uses": "Synthetic source text",
            "mechanism": None,
            "side_effects": None,
            "precautions": None,
            "contraindications": None,
            "interactions": None,
            "source_name": "DailyMed (U.S. National Library of Medicine)",
            "source_reference": "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=synthetic",
            "source_published_date": None,
        }
        with patch.object(prescription_routes, "get_medicine_information", return_value=sourced) as lookup:
            response = self.client.get(f"/api/prescriptions/{prescription_id}/medicine-information/{medicine_id}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["uses"], "Synthetic source text")
        self.assertEqual(lookup.call_args.args[1:4], (self.owner.id, prescription_id, medicine_id))

        with patch.object(
            prescription_routes,
            "get_medicine_information",
            side_effect=prescription_routes.MedicineInformationPrescriptionNotFoundError(),
        ):
            hidden = self.client.get(f"/api/prescriptions/{prescription_id}/medicine-information/{medicine_id}")
        self.assertEqual(hidden.status_code, 404)
        self.assertEqual(hidden.json()["detail"], "Medicine information not found")


if __name__ == "__main__":
    unittest.main()
