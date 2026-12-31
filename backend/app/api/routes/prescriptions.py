"""Authenticated prescription upload routes."""

import logging
import os
from pathlib import Path
from typing import Literal
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.database.session import get_db
from app.models import User
from app.schemas.prescription import (
    PrescriptionOCRResponse,
    PrescriptionResponse,
    PrescriptionUploadResponse,
)
from app.schemas.medicine_extraction import MedicineExtractionResponse
from app.schemas.medicine_information import MedicineInformationResponse
from app.schemas.prescription_medicine import (
    MedicineConfirmationRequest,
    MedicineConfirmationResponse,
)
from app.services.prescription_service import (
    MAX_UPLOAD_SIZE_BYTES,
    InvalidUploadError,
    PatientProfileNotFoundError,
    UploadStorageError,
    UploadTooLargeError,
    UnsupportedUploadExtensionError,
    create_prescription_upload,
    get_prescription,
    get_prescription_document,
    list_prescriptions,
    open_document_descriptor,
)
from app.services.prescription_ocr_service import (
    PrescriptionOCRFailure,
    PrescriptionOCRNotFoundError,
    PrescriptionOCRUnreadableDocumentError,
    PrescriptionOCREngineUnavailableError,
    PrescriptionOCRUnsupportedLanguageError,
    PrescriptionOCRUnsupportedModeError,
    PrescriptionOCRUnsupportedDocumentError,
    process_prescription_ocr,
)
from app.services.medicine_extraction_service import (
    MedicineExtractionNotFoundError,
    extract_prescription_medicines,
)
from app.services.medicine_information_service import (
    MedicineInformationCatalogueEntryNotFoundError,
    MedicineInformationPrescriptionNotFoundError,
    get_medicine_information,
)
from app.services.prescription_medicine_service import (
    MedicineCandidateInvalidError,
    MedicineCatalogueEntryNotFoundError,
    MedicineConfirmationCandidatesUnavailableError,
    MedicineConfirmationDuplicateError,
    confirm_prescription_medicines,
)

router = APIRouter(prefix="/prescriptions", tags=["prescriptions"])
logger = logging.getLogger(__name__)


class _DescriptorStreamingResponse(StreamingResponse):
    """Stream an already-open file descriptor and close it on every exit path."""

    def __init__(self, descriptor: int, *, size: int, media_type: str, filename: str):
        self.file_handle = None
        try:
            self.file_handle = os.fdopen(descriptor, "rb", closefd=True)

            def chunks():
                try:
                    while True:
                        chunk = self.file_handle.read(64 * 1024)
                        if not chunk:
                            break
                        yield chunk
                finally:
                    self.file_handle.close()

            headers = {
                "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename, safe='')}",
                "Content-Length": str(size),
            }
            super().__init__(chunks(), media_type=media_type, headers=headers)
        except Exception:
            if self.file_handle is not None:
                self.file_handle.close()
            else:
                os.close(descriptor)
            raise

    async def __call__(self, scope, receive, send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.file_handle.close()


@router.get("", response_model=list[PrescriptionResponse])
def read_prescriptions(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[PrescriptionResponse]:
    """List prescriptions belonging to profiles owned by the current user."""
    try:
        prescriptions = list_prescriptions(db, current_user.id, limit=limit, offset=offset)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Internal server error") from None
    return [PrescriptionResponse.model_validate(prescription) for prescription in prescriptions]


@router.get("/{prescription_id}/document", response_class=StreamingResponse)
def download_prescription_document(
    prescription_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StreamingResponse:
    """Download an owned prescription document from private storage."""
    try:
        document = get_prescription_document(db, current_user.id, prescription_id)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Internal server error") from None
    if document is None:
        raise HTTPException(status_code=404, detail="Prescription document not found")

    opened = open_document_descriptor(document)
    if opened is None:
        raise HTTPException(status_code=404, detail="Prescription document not found")
    descriptor, size = opened
    download_name = Path(document.original_filename.replace("\\", "/")).name
    download_name = download_name.replace("\r", "").replace("\n", "") or "prescription-document"
    try:
        return _DescriptorStreamingResponse(
            descriptor,
            size=size,
            media_type=document.media_type,
            filename=download_name,
        )
    except Exception:
        raise HTTPException(status_code=500, detail="Internal server error") from None


@router.get("/{prescription_id}", response_model=PrescriptionResponse)
def read_prescription(
    prescription_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PrescriptionResponse:
    """Return safe metadata for one prescription owned by the current user."""
    try:
        prescription = get_prescription(db, current_user.id, prescription_id)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Internal server error") from None
    if prescription is None:
        raise HTTPException(status_code=404, detail="Prescription not found")
    return PrescriptionResponse.model_validate(prescription)


@router.get(
    "/{prescription_id}/medicine-information/{medicine_id}",
    response_model=MedicineInformationResponse,
)
def read_medicine_information(
    prescription_id: UUID,
    medicine_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MedicineInformationResponse:
    """Return sourced catalogue information for a catalogue match the user selected."""
    try:
        result = get_medicine_information(db, current_user.id, prescription_id, medicine_id)
    except (MedicineInformationPrescriptionNotFoundError, MedicineInformationCatalogueEntryNotFoundError):
        raise HTTPException(status_code=404, detail="Medicine information not found") from None
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Internal server error") from None
    return MedicineInformationResponse.model_validate(result)


@router.post("/{prescription_id}/ocr", response_model=PrescriptionOCRResponse)
def process_ocr(
    prescription_id: UUID,
    mode: Literal["printed", "handwritten"] = Query(default="printed"),
    language: Literal["eng", "fra", "eng+fra"] = Query(default="eng+fra"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PrescriptionOCRResponse:
    """Run TrOCR for an owned prescription image and return raw OCR text."""
    try:
        result = process_prescription_ocr(
            db,
            current_user.id,
            prescription_id,
            mode=mode,
            language=language,
        )
    except PrescriptionOCRNotFoundError:
        raise HTTPException(status_code=404, detail="Prescription document not found") from None
    except PrescriptionOCRUnsupportedDocumentError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from None
    except PrescriptionOCRUnreadableDocumentError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    except PrescriptionOCRUnsupportedLanguageError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except PrescriptionOCRUnsupportedModeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except PrescriptionOCREngineUnavailableError:
        raise HTTPException(
            status_code=503,
            detail="The selected OCR engine or language data is unavailable",
        ) from None
    except PrescriptionOCRFailure:
        raise HTTPException(status_code=500, detail="OCR processing failed") from None
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Internal server error") from None
    return PrescriptionOCRResponse(
        prescription_id=result.prescription_id,
        extracted_text=result.extracted_text,
        processing_status=result.processing_status,
        line_count=result.line_count,
        segmentation_status=result.segmentation_status,
        verified=False,
    )


@router.get(
    "/{prescription_id}/medicine-extraction",
    response_model=MedicineExtractionResponse,
)
@router.post(
    "/{prescription_id}/medicine-extraction",
    response_model=MedicineExtractionResponse,
)
def extract_medicines(
    prescription_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MedicineExtractionResponse:
    """Return unverified medicine candidates from an owned prescription's OCR."""
    try:
        result = extract_prescription_medicines(db, current_user.id, prescription_id)
    except MedicineExtractionNotFoundError:
        raise HTTPException(status_code=404, detail="Prescription not found") from None
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Internal server error") from None
    return MedicineExtractionResponse.model_validate(result)


@router.post("", response_model=PrescriptionUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_prescription(
    patient_profile_id: UUID = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PrescriptionUploadResponse:
    """Store a validated prescription image or PDF for an owned profile."""
    try:
        content = await file.read(MAX_UPLOAD_SIZE_BYTES + 1)
        if len(content) > MAX_UPLOAD_SIZE_BYTES:
            raise HTTPException(status_code=413, detail="Uploaded file exceeds the size limit")

        try:
            prescription, document = create_prescription_upload(
                db,
                current_user.id,
                patient_profile_id,
                file.filename or "",
                content,
            )
        except UnsupportedUploadExtensionError as exc:
            raise HTTPException(status_code=415, detail=str(exc)) from None
        except InvalidUploadError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        except UploadTooLargeError as exc:
            raise HTTPException(status_code=413, detail=str(exc)) from None
        except PatientProfileNotFoundError:
            raise HTTPException(status_code=404, detail="Patient profile not found") from None
        except UploadStorageError:
            raise HTTPException(status_code=500, detail="Internal server error") from None
        except SQLAlchemyError:
            raise HTTPException(status_code=500, detail="Internal server error") from None

        return PrescriptionUploadResponse(
            prescription_id=prescription.id,
            patient_profile_id=prescription.patient_profile_id,
            document_id=document.id,
            document_type=document.document_type,
            media_type=document.media_type,
            byte_size=document.byte_size,
        )
    finally:
        try:
            await file.close()
        except Exception:
            logger.warning("Could not close uploaded prescription file")


@router.post(
    "/{prescription_id}/medicine-confirmations",
    response_model=MedicineConfirmationResponse,
)
def confirm_medicines(
    prescription_id: UUID,
    request: MedicineConfirmationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MedicineConfirmationResponse:
    """Persist only the medicine rows the user explicitly confirmed."""
    try:
        records = confirm_prescription_medicines(
            db,
            current_user.id,
            prescription_id,
            request.confirmations,
        )
    except MedicineExtractionNotFoundError:
        raise HTTPException(status_code=404, detail="Prescription not found") from None
    except MedicineConfirmationCandidatesUnavailableError:
        raise HTTPException(status_code=409, detail="Medicine candidates are unavailable") from None
    except MedicineCandidateInvalidError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except MedicineCatalogueEntryNotFoundError:
        raise HTTPException(status_code=422, detail="Selected catalogue medicine not found") from None
    except MedicineConfirmationDuplicateError:
        raise HTTPException(status_code=409, detail="One or more medicine entries were already confirmed") from None
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Internal server error") from None

    return MedicineConfirmationResponse(
        prescription_id=prescription_id,
        medicines=[
            {
                "id": record.id,
                "line_number": record.line_number,
                "medicine_id": record.medicine_id,
                "verified_medicine_name": record.verified_medicine_name,
                "verified_dosage_form": record.verified_dosage_form,
                "verified_strength": record.verified_strength,
                "verified_dosage": record.verified_dosage,
                "verified_frequency": record.verified_frequency,
                "verified_duration": record.verified_duration,
                "verified_route": record.verified_route,
                "verified_additional_instructions": record.verified_additional_instructions,
                "verification_status": record.verification_status,
                "verified_at": record.verified_at,
            }
            for record in records
        ],
    )
