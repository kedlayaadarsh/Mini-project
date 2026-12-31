"""Owned prescription OCR orchestration and persistence."""

from __future__ import annotations

import os
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.orm import Session

from app.ai_engine.prescription_ocr.trocr_engine import (
    OCRInferenceError,
    OCRModelLoadError,
    OCRUnsupportedImageError,
    OCRTextResult,
    TrocrEngine,
    get_trocr_engine,
)
from app.ai_engine.prescription_ocr.tesseract_engine import (
    TesseractEngine,
    TesseractEngineUnavailableError,
    TesseractInferenceError,
    TesseractLanguageDataUnavailableError,
    TesseractUnsupportedLanguageError,
    get_tesseract_engine,
)
from app.services.prescription_service import (
    MAX_UPLOAD_SIZE_BYTES,
    get_prescription,
    get_prescription_document,
    open_document_descriptor,
)

SUPPORTED_MEDIA_TYPES = {"image/png", "image/jpeg", "image/gif", "image/webp"}


class PrescriptionOCRNotFoundError(Exception):
    """No owned prescription document or private file was found."""


class PrescriptionOCRUnsupportedDocumentError(Exception):
    """The document type is not supported by image-only TrOCR processing."""


class PrescriptionOCRUnreadableDocumentError(Exception):
    """The document bytes are not a readable supported image."""


class PrescriptionOCRFailure(Exception):
    """OCR model loading or inference failed."""


class PrescriptionOCREngineUnavailableError(Exception):
    """The selected OCR engine or required language data is not installed."""


class PrescriptionOCRUnsupportedLanguageError(Exception):
    """The requested OCR language is not supported."""


class PrescriptionOCRUnsupportedModeError(Exception):
    """The requested OCR recognition mode is not supported."""


@dataclass(frozen=True)
class PrescriptionOCRResult:
    prescription_id: UUID
    extracted_text: str
    processing_status: str
    line_count: int = 0
    segmentation_status: str = "segmented"


def _commit_or_rollback(db: Session) -> None:
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise


def _mark_failed(db: Session, document) -> None:
    document.processing_status = "failed"
    _commit_or_rollback(db)


def process_prescription_ocr(
    db: Session,
    owner_user_id: UUID,
    prescription_id: UUID,
    *,
    mode: str = "printed",
    language: str = "eng+fra",
    engine: TrocrEngine | None = None,
    printed_engine: TesseractEngine | None = None,
) -> PrescriptionOCRResult:
    """Select printed Tesseract or handwritten TrOCR for an owned image."""
    document = get_prescription_document(db, owner_user_id, prescription_id)
    if document is None:
        raise PrescriptionOCRNotFoundError("Prescription document not found")
    if document.media_type == "application/pdf":
        raise PrescriptionOCRUnsupportedDocumentError("PDF OCR processing is not supported")
    if document.media_type not in SUPPORTED_MEDIA_TYPES:
        raise PrescriptionOCRUnsupportedDocumentError("Unsupported prescription image format")
    if mode not in {"printed", "handwritten"}:
        raise PrescriptionOCRUnsupportedModeError("Unsupported OCR mode")

    opened = open_document_descriptor(document)
    if opened is None:
        raise PrescriptionOCRNotFoundError("Prescription document not found")
    descriptor, stored_size = opened
    if stored_size <= 0 or stored_size > MAX_UPLOAD_SIZE_BYTES:
        os.close(descriptor)
        raise PrescriptionOCRUnreadableDocumentError("Prescription image cannot be processed")
    source = None
    try:
        source = os.fdopen(descriptor, "rb")
        descriptor = -1  # The file object now owns the descriptor.
        with source:
            content = source.read(MAX_UPLOAD_SIZE_BYTES + 1)
    except OSError:
        if descriptor >= 0:
            try:
                os.close(descriptor)
            except OSError:
                pass
        raise PrescriptionOCRUnreadableDocumentError("Prescription image cannot be processed") from None
    if not content or len(content) > MAX_UPLOAD_SIZE_BYTES:
        raise PrescriptionOCRUnreadableDocumentError("Prescription image cannot be processed")

    prescription = get_prescription(db, owner_user_id, prescription_id)
    if prescription is None:
        raise PrescriptionOCRNotFoundError("Prescription document not found")

    document.processing_status = "processing"
    _commit_or_rollback(db)

    active_engine = (
        (printed_engine or get_tesseract_engine())
        if mode == "printed"
        else (engine or get_trocr_engine())
    )
    try:
        if mode == "printed":
            inference_result: OCRTextResult = active_engine.extract_text_with_metadata(
                content,
                expected_media_type=document.media_type,
                language=language,
            )
        else:
            inference_result = active_engine.extract_text_with_metadata(
                content,
                expected_media_type=document.media_type,
            )
    except TesseractUnsupportedLanguageError:
        _mark_failed(db, document)
        raise PrescriptionOCRUnsupportedLanguageError("Supported OCR languages are English and French") from None
    except (TesseractEngineUnavailableError, TesseractLanguageDataUnavailableError):
        _mark_failed(db, document)
        raise PrescriptionOCREngineUnavailableError(
            "The selected OCR engine or language data is unavailable"
        ) from None
    except TesseractInferenceError:
        _mark_failed(db, document)
        raise PrescriptionOCRFailure("OCR processing failed") from None
    except OCRUnsupportedImageError:
        _mark_failed(db, document)
        raise PrescriptionOCRUnreadableDocumentError("Prescription image cannot be processed") from None
    except (OCRInferenceError, OCRModelLoadError):
        _mark_failed(db, document)
        raise PrescriptionOCRFailure("OCR processing failed") from None
    except Exception:
        _mark_failed(db, document)
        raise PrescriptionOCRFailure("OCR processing failed") from None

    if not isinstance(inference_result, OCRTextResult) or not isinstance(inference_result.text, str):
        _mark_failed(db, document)
        raise PrescriptionOCRFailure("OCR processing failed")

    # Keep positional newlines (including an empty recognized crop) so medicine
    # extraction line_number values still map to detected source lines.
    extracted_text = inference_result.text
    has_text = bool(extracted_text.strip())
    if not has_text:
        extracted_text = ""
    processing_status = "processed" if has_text else "failed"
    document.processing_status = processing_status
    if has_text:
        prescription.ocr_result = {"text": extracted_text}
    _commit_or_rollback(db)
    return PrescriptionOCRResult(
        prescription_id=prescription.id,
        extracted_text=extracted_text,
        processing_status=processing_status,
        line_count=inference_result.line_count,
        segmentation_status=inference_result.segmentation_status,
    )
