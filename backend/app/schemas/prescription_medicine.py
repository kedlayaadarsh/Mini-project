"""Schemas for explicit user confirmation of prescription medicine entries."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _trim_optional_text(value: object, *, maximum: int, field_name: str) -> object:
    if value is None:
        return None
    if not isinstance(value, str):
        return value
    value = value.strip()
    if not value:
        raise ValueError(f"{field_name} cannot be blank")
    if len(value) > maximum:
        raise ValueError(f"{field_name} is too long")
    return value


class MedicineConfirmationInput(BaseModel):
    """Corrected values plus an explicit user confirmation for one entry."""

    candidate_index: int = Field(ge=0, le=999)
    line_number: int = Field(ge=1, strict=True)
    confirmed: Literal[True]
    manual_entry: bool = False
    medicine_name: str = Field(min_length=1, max_length=250)
    medicine_id: UUID | None = None
    dosage_form: str | None = Field(default=None, max_length=100)
    strength: str | None = Field(default=None, max_length=100)
    dosage: str | None = Field(default=None, max_length=200)
    frequency: str | None = Field(default=None, max_length=200)
    duration: str | None = Field(default=None, max_length=200)
    route: str | None = Field(default=None, max_length=100)
    additional_instructions: str | None = Field(default=None, max_length=4000)

    model_config = ConfigDict(extra="forbid")

    @field_validator("medicine_name", mode="before")
    @classmethod
    def trim_medicine_name(cls, value: object) -> object:
        return _trim_optional_text(value, maximum=250, field_name="medicine_name")

    @field_validator(
        "dosage_form", "strength", "dosage", "frequency", "duration", "route", "additional_instructions", mode="before"
    )
    @classmethod
    def trim_details(cls, value: object, info) -> object:
        limits = {
            "dosage_form": 100,
            "strength": 100,
            "dosage": 200,
            "frequency": 200,
            "duration": 200,
            "route": 100,
            "additional_instructions": 4000,
        }
        return _trim_optional_text(value, maximum=limits[info.field_name], field_name=info.field_name)


class MedicineConfirmationRequest(BaseModel):
    confirmations: list[MedicineConfirmationInput] = Field(min_length=1, max_length=100)

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def unique_line_numbers(self) -> "MedicineConfirmationRequest":
        line_numbers = [item.line_number for item in self.confirmations]
        if len(set(line_numbers)) != len(line_numbers):
            raise ValueError("line_number values must be unique within a request")
        return self


class ConfirmedPrescriptionMedicineResponse(BaseModel):
    id: UUID
    line_number: int
    medicine_id: UUID | None
    verified_medicine_name: str
    verified_dosage_form: str | None
    verified_strength: str | None
    verified_dosage: str | None
    verified_frequency: str | None
    verified_duration: str | None
    verified_route: str | None
    verified_additional_instructions: str | None
    verification_status: str
    verified_at: datetime

    model_config = ConfigDict(extra="forbid")


class MedicineConfirmationResponse(BaseModel):
    prescription_id: UUID
    medicines: list[ConfirmedPrescriptionMedicineResponse]
    verified: Literal[True] = True
    review_notice: str = "Verify each entry against the original prescription."

    model_config = ConfigDict(extra="forbid")
