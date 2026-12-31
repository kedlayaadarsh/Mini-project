"""Validation and safe response schemas for user-managed reminders."""

from datetime import date, datetime, time
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ReminderScheduleFields(BaseModel):
    frequency: Literal["daily", "weekly"]
    times: list[time] = Field(min_length=1, max_length=4)
    days_of_week: list[int] = Field(default_factory=list, max_length=7)
    timezone: str = Field(min_length=1, max_length=64)
    starts_on: date
    ends_on: date | None = None

    model_config = ConfigDict(extra="forbid")

    @field_validator("times")
    @classmethod
    def unique_times(cls, values: list[time]) -> list[time]:
        if len(set(values)) != len(values):
            raise ValueError("Reminder times must be unique")
        return sorted(values)

    @field_validator("days_of_week")
    @classmethod
    def valid_days(cls, values: list[int]) -> list[int]:
        if any(value < 1 or value > 7 for value in values) or len(set(values)) != len(values):
            raise ValueError("days_of_week must contain unique ISO weekday values from 1 to 7")
        return sorted(values)

    @model_validator(mode="after")
    def valid_range_and_frequency(self) -> "ReminderScheduleFields":
        if self.frequency == "weekly" and not self.days_of_week:
            raise ValueError("Weekly reminders need at least one weekday")
        if self.frequency == "daily" and self.days_of_week:
            raise ValueError("Daily reminders do not take weekday values")
        if self.ends_on is not None and self.ends_on < self.starts_on:
            raise ValueError("ends_on must be on or after starts_on")
        return self


class ReminderCreate(ReminderScheduleFields):
    prescription_medicine_id: UUID
    title: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("title", mode="before")
    @classmethod
    def normalize_title(cls, value: object) -> object:
        if value is None:
            return value
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("title cannot be blank")
        return value


class ReminderUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)
    frequency: Literal["daily", "weekly"] | None = None
    times: list[time] | None = Field(default=None, min_length=1, max_length=4)
    days_of_week: list[int] | None = Field(default=None, max_length=7)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    starts_on: date | None = None
    ends_on: date | None = None

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def at_least_one_field(self) -> "ReminderUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        return self


class ReminderActionInput(BaseModel):
    scheduled_for: datetime | None = None
    notes: str | None = Field(default=None, max_length=2000)

    model_config = ConfigDict(extra="forbid")


class ReminderResponse(BaseModel):
    id: UUID
    prescription_medicine_id: UUID | None
    medicine_name: str | None
    title: str
    frequency: str
    times: list[time]
    days_of_week: list[int]
    timezone: str
    starts_on: date
    ends_on: date | None
    next_trigger_at: datetime | None
    notes: str | None
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class ReminderLogResponse(BaseModel):
    id: UUID
    scheduled_for: datetime
    notification_delivery_status: str
    notification_sent_at: datetime | None
    medication_action: str
    medication_action_at: datetime | None
    notes: str | None = None

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class ConfirmedMedicineOption(BaseModel):
    prescription_medicine_id: UUID
    prescription_id: UUID
    medicine_name: str
    strength: str | None
    dosage: str | None
    frequency: str | None
    duration: str | None
