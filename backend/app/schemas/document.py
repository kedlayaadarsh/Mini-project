"""Safe healthcare document API contracts."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

DocumentCategory = Literal[
    "lab_report", "blood_report", "scan_report", "discharge_summary",
    "consultation_document", "bill", "other", "prescription",
]


class HealthcareDocumentUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=250)
    document_type: DocumentCategory | None = None
    facility_name: str | None = Field(default=None, max_length=250)
    visit_date: date | None = None
    appointment_id: UUID | None = None

    model_config = ConfigDict(extra="forbid")

    @field_validator("title", "facility_name")
    @classmethod
    def trim_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Value cannot be blank")
        return cleaned

    @model_validator(mode="after")
    def require_update(self) -> "HealthcareDocumentUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        return self


class HealthcareDocumentResponse(BaseModel):
    id: UUID
    patient_profile_id: UUID
    appointment_id: UUID | None
    document_type: str
    title: str | None
    facility_name: str | None
    visit_date: date | None
    original_filename: str
    media_type: str
    byte_size: int
    processing_status: str
    verification_status: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True, extra="ignore")
