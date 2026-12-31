"""Unified timeline item schema."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class HealthRecordItem(BaseModel):
    id: str
    record_type: Literal["prescription", "medicine", "reminder", "reminder_action", "appointment", "document", "healthcare_record"]
    title: str
    occurred_at: datetime
    summary: str | None = None
    href: str | None = None

    model_config = ConfigDict(extra="forbid")
