"""Safe current-user profile contracts."""

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ProfilePatientResponse(BaseModel):
    id: UUID
    display_name: str
    date_of_birth: date | None
    relationship_label: str | None

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class ProfileResponse(BaseModel):
    id: UUID
    email: str
    display_name: str | None
    is_active: bool
    created_at: datetime
    patient_profile: ProfilePatientResponse

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class ProfileUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=200)
    date_of_birth: date | None = None

    model_config = ConfigDict(extra="forbid")

    @field_validator("display_name", mode="before")
    @classmethod
    def trim_display_name(cls, value: object) -> object:
        if value is None:
            raise ValueError("display_name cannot be null")
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("display_name cannot be blank")
        return value

    @model_validator(mode="after")
    def nonempty(self) -> "ProfileUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        return self
