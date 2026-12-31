"""Schemas for prescription upload responses."""

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class PrescriptionUploadResponse(BaseModel):
    """Safe metadata returned after a prescription file is stored."""

    prescription_id: UUID
    patient_profile_id: UUID
    document_id: UUID
    document_type: str
    media_type: str
    byte_size: int

    model_config = ConfigDict(extra="forbid")


class PrescriptionDocumentMetadata(BaseModel):
    """Document information safe to return to the owning user."""

    id: UUID
    document_type: str
    original_filename: str
    media_type: str
    byte_size: int
    processing_status: str
    verification_status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class PrescriptionResponse(BaseModel):
    """Safe prescription metadata with its uploaded document metadata."""

    id: UUID
    patient_profile_id: UUID
    prescriber_name: str | None
    issued_on: date | None
    verification_status: str
    created_at: datetime
    updated_at: datetime
    documents: list[PrescriptionDocumentMetadata] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class PrescriptionOCRResponse(BaseModel):
    """Raw OCR output; it is not verified medical information."""

    prescription_id: UUID
    extracted_text: str
    processing_status: str
    line_count: int
    segmentation_status: str
    verified: bool = False

    model_config = ConfigDict(extra="forbid")
