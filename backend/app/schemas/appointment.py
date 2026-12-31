"""Appointment request and response schemas."""

from datetime import date, datetime, time
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _trim_required(value: object, field: str, limit: int) -> object:
    if isinstance(value, str):
        value = value.strip()
        if not value:
            raise ValueError(f"{field} cannot be blank")
        if len(value) > limit:
            raise ValueError(f"{field} is too long")
    return value


class AppointmentCreate(BaseModel):
    facility_name: str = Field(min_length=1, max_length=250)
    doctor_name: str | None = Field(default=None, max_length=200)
    appointment_date: date
    appointment_time: time
    address: str | None = Field(default=None, max_length=2000)
    visit_purpose: str | None = Field(default=None, max_length=500)
    notes: str | None = Field(default=None, max_length=5000)
    reminder_enabled: bool = False

    model_config = ConfigDict(extra="forbid")

    @field_validator("facility_name")
    @classmethod
    def trim_facility(cls, value: str) -> str:
        return _trim_required(value, "facility_name", 250)

    @model_validator(mode="after")
    def appointment_must_be_future(self) -> "AppointmentCreate":
        current_date, current_time = date.today(), datetime.now().time().replace(tzinfo=None)
        if self.appointment_date < current_date or (self.appointment_date == current_date and self.appointment_time.replace(tzinfo=None) <= current_time):
            raise ValueError("appointment_date cannot be in the past")
        return self


class AppointmentUpdate(BaseModel):
    facility_name: str | None = Field(default=None, min_length=1, max_length=250)
    doctor_name: str | None = Field(default=None, max_length=200)
    appointment_date: date | None = None
    appointment_time: time | None = None
    address: str | None = Field(default=None, max_length=2000)
    visit_purpose: str | None = Field(default=None, max_length=500)
    notes: str | None = Field(default=None, max_length=5000)
    reminder_enabled: bool | None = None

    model_config = ConfigDict(extra="forbid")

    @field_validator("facility_name")
    @classmethod
    def trim_facility(cls, value: str | None) -> str | None:
        if value is None:
            raise ValueError("facility_name cannot be null")
        return _trim_required(value, "facility_name", 250)

    @model_validator(mode="after")
    def requires_update_fields(self) -> "AppointmentUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        if self.appointment_date is not None and self.appointment_date < date.today():
            raise ValueError("appointment_date cannot be in the past")
        return self


class AppointmentResponse(BaseModel):
    id: UUID
    facility_name: str
    doctor_name: str | None
    appointment_date: date
    appointment_time: time
    address: str | None
    visit_purpose: str | None
    notes: str | None
    status: str
    reminder_enabled: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True, extra="ignore")
