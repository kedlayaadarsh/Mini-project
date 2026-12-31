"""Pydantic schemas for patient profile operations."""

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _trim_display_name(value: object) -> object:
    if isinstance(value, str):
        value = value.strip()
        if not value:
            raise ValueError("display_name cannot be empty")
    return value


class PatientProfileCreate(BaseModel):
    display_name: str = Field(min_length=1, max_length=200)
    date_of_birth: date | None = None
    relationship_label: str | None = Field(default=None, max_length=50)

    model_config = ConfigDict(extra="forbid")

    @field_validator("display_name", mode="before")
    @classmethod
    def trim_display_name(cls, value: object) -> object:
        return _trim_display_name(value)


class PatientProfileUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=200)
    date_of_birth: date | None = None
    relationship_label: str | None = Field(default=None, max_length=50)

    model_config = ConfigDict(extra="forbid")

    @field_validator("display_name", mode="before")
    @classmethod
    def validate_display_name(cls, value: object) -> object:
        if value is None:
            raise ValueError("display_name cannot be null")
        return _trim_display_name(value)

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> "PatientProfileUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        return self


class PatientProfileResponse(BaseModel):
    id: UUID
    display_name: str
    date_of_birth: date | None
    relationship_label: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True, extra="ignore")
