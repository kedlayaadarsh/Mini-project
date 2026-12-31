import io
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch
from uuid import uuid4

from PIL import Image

from app.ai_engine.prescription_ocr.tesseract_engine import TesseractEngineUnavailableError
from app.models import HealthcareDocument, Prescription
from app.services.prescription_ocr_service import (
    PrescriptionOCRFailure,
    PrescriptionOCREngineUnavailableError,
    PrescriptionOCRNotFoundError,
    PrescriptionOCRUnreadableDocumentError,
    PrescriptionOCRUnsupportedDocumentError,
    process_prescription_ocr,
)
from app.ai_engine.prescription_ocr.trocr_engine import (
    OCRInferenceError,
    OCRTextResult,
    OCRUnsupportedImageError,
)


def make_png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (2, 2), color=(15, 30, 45)).save(buffer, format="PNG")
    return buffer.getvalue()


class PrescriptionOCRServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db = MagicMock()
        self.owner_id = uuid4()
        self.prescription_id = uuid4()
        self.profile_id = uuid4()
        now = datetime.now(timezone.utc)
        self.prescription = Prescription(
            id=self.prescription_id,
            patient_profile_id=self.profile_id,
            verification_status="pending",
            created_at=now,
            updated_at=now,
        )
        self.document = HealthcareDocument(
            id=uuid4(),
            patient_profile_id=self.profile_id,
            prescription_id=self.prescription_id,
            document_type="prescription",
            storage_key=f"{uuid4().hex}.png",
            original_filename="source.png",
            media_type="image/png",
            byte_size=10,
            processing_status="uploaded",
            verification_status="pending",
            created_at=now,
            updated_at=now,
        )
        self.temp_dir = tempfile.TemporaryDirectory()
        self.image_path = Path(self.temp_dir.name) / "image.png"
        self.image_content = make_png()
        self.image_path.write_bytes(self.image_content)
        self.engine = MagicMock()
        self.engine.extract_text_with_metadata.return_value = OCRTextResult(
            text="OCR result\nSecond line", line_count=2, segmentation_status="segmented"
        )
        self.document_lookup = patch(
            "app.services.prescription_ocr_service.get_prescription_document",
            return_value=self.document,
        )
        self.prescription_lookup = patch(
            "app.services.prescription_ocr_service.get_prescription",
            return_value=self.prescription,
        )
        self.document_lookup_mock = self.document_lookup.start()
        self.prescription_lookup.start()
        self.descriptor_patch = patch(
            "app.services.prescription_ocr_service.open_document_descriptor",
            side_effect=self.open_document,
        )
        self.descriptor_patch.start()

    def tearDown(self) -> None:
        self.document_lookup.stop()
        self.prescription_lookup.stop()
        self.descriptor_patch.stop()
        self.temp_dir.cleanup()

    def open_document(self, _document):
        descriptor = os.open(self.image_path, os.O_RDONLY)
        return descriptor, len(self.image_content)

    def process(self):
        return process_prescription_ocr(
            self.db,
            self.owner_id,
            self.prescription_id,
            mode="handwritten",
            engine=self.engine,
        )

    def test_owned_image_runs_ocr_and_persists_raw_unverified_text(self) -> None:
        result = self.process()

        self.assertEqual(result.prescription_id, self.prescription_id)
        self.assertEqual(result.extracted_text, "OCR result\nSecond line")
        self.assertEqual(result.processing_status, "processed")
        self.assertEqual(result.line_count, 2)
        self.assertEqual(result.segmentation_status, "segmented")
        self.assertEqual(self.prescription.ocr_result, {"text": "OCR result\nSecond line"})
        self.assertEqual(self.document.processing_status, "processed")
        self.assertEqual(self.prescription.verification_status, "pending")
        self.document_lookup_mock.assert_called_once_with(self.db, self.owner_id, self.prescription_id)
        self.engine.extract_text_with_metadata.assert_called_once_with(
            self.image_content,
            expected_media_type="image/png",
        )
        self.assertEqual(self.db.commit.call_count, 2)

    def test_printed_mode_selects_tesseract_without_calling_trocr(self) -> None:
        printed_engine = MagicMock()
        printed_engine.extract_text_with_metadata.return_value = OCRTextResult(
            text="Ligne imprimée\nDeuxième ligne", line_count=2, segmentation_status="segmented"
        )

        result = process_prescription_ocr(
            self.db,
            self.owner_id,
            self.prescription_id,
            mode="printed",
            language="fra",
            printed_engine=printed_engine,
        )

        self.assertEqual(result.extracted_text, "Ligne imprimée\nDeuxième ligne")
        printed_engine.extract_text_with_metadata.assert_called_once_with(
            self.image_content,
            expected_media_type="image/png",
            language="fra",
        )
        self.engine.extract_text_with_metadata.assert_not_called()

    def test_printed_mode_reports_unavailable_tesseract_without_falling_back_to_trocr(self) -> None:
        self.prescription.ocr_result = {"text": "previous OCR"}
        printed_engine = MagicMock()
        printed_engine.extract_text_with_metadata.side_effect = TesseractEngineUnavailableError()

        with self.assertRaises(PrescriptionOCREngineUnavailableError):
            process_prescription_ocr(
                self.db,
                self.owner_id,
                self.prescription_id,
                mode="printed",
                language="eng",
                printed_engine=printed_engine,
            )

        self.assertEqual(self.prescription.ocr_result, {"text": "previous OCR"})
        self.assertEqual(self.document.processing_status, "failed")
        self.engine.extract_text_with_metadata.assert_not_called()

    def test_missing_owned_document_is_not_found(self) -> None:
        with patch(
            "app.services.prescription_ocr_service.get_prescription_document",
            return_value=None,
        ):
            with self.assertRaises(PrescriptionOCRNotFoundError):
                self.process()
        self.engine.extract_text_with_metadata.assert_not_called()

    def test_pdf_is_rejected_without_running_image_inference(self) -> None:
        self.document.media_type = "application/pdf"

        with self.assertRaises(PrescriptionOCRUnsupportedDocumentError):
            self.process()

        self.engine.extract_text_with_metadata.assert_not_called()

    def test_missing_private_file_is_not_found(self) -> None:
        with patch(
            "app.services.prescription_ocr_service.open_document_descriptor",
            return_value=None,
        ):
            with self.assertRaises(PrescriptionOCRNotFoundError):
                self.process()
        self.engine.extract_text_with_metadata.assert_not_called()

    def test_unreadable_image_marks_processing_failed(self) -> None:
        self.engine.extract_text_with_metadata.side_effect = OCRUnsupportedImageError("private decoder detail")

        with self.assertRaises(PrescriptionOCRUnreadableDocumentError):
            self.process()

        self.assertEqual(self.document.processing_status, "failed")
        self.assertEqual(self.db.commit.call_count, 2)

    def test_model_failure_marks_processing_failed_and_returns_safe_error(self) -> None:
        self.prescription.ocr_result = {"text": "previous OCR result"}
        self.engine.extract_text_with_metadata.side_effect = OCRInferenceError("private model detail")

        with self.assertRaisesRegex(PrescriptionOCRFailure, "OCR processing failed"):
            self.process()

        self.assertEqual(self.document.processing_status, "failed")
        self.assertEqual(self.prescription.ocr_result, {"text": "previous OCR result"})
        self.assertNotIn("private model detail", str(self.document.processing_status))

    def test_unreadable_image_preserves_previous_ocr_result(self) -> None:
        self.prescription.ocr_result = {"text": "previous OCR result"}
        self.engine.extract_text_with_metadata.side_effect = OCRUnsupportedImageError("private decoder detail")

        with self.assertRaises(PrescriptionOCRUnreadableDocumentError):
            self.process()

        self.assertEqual(self.prescription.ocr_result, {"text": "previous OCR result"})
        self.assertEqual(self.document.processing_status, "failed")

    def test_empty_ocr_output_returns_failed_status_without_guessing(self) -> None:
        self.engine.extract_text_with_metadata.return_value = OCRTextResult(
            text="  ", line_count=1, segmentation_status="segmented"
        )

        result = self.process()

        self.assertEqual(result.extracted_text, "")
        self.assertEqual(result.processing_status, "failed")
        self.assertIsNone(self.prescription.ocr_result)

    def test_empty_ocr_retry_preserves_previous_ocr_result(self) -> None:
        self.prescription.ocr_result = {"text": "previous OCR result"}
        self.engine.extract_text_with_metadata.return_value = OCRTextResult(
            text="  ", line_count=1, segmentation_status="segmented"
        )

        result = self.process()

        self.assertEqual(result.processing_status, "failed")
        self.assertEqual(self.prescription.ocr_result, {"text": "previous OCR result"})


if __name__ == "__main__":
    unittest.main()
