"""Sourced general medicine information returned for a catalogue identity."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class MedicineInformationResponse(BaseModel):
    medicine_id: UUID
    status: Literal["found", "not_found", "unavailable"]
    generic_name: str
    brand_names: list[str]
    dosage_form: str | None = None
    route: str | None = None
    category: str | None = None
    uses: str | None = None
    mechanism: str | None = None
    side_effects: str | None = None
    precautions: str | None = None
    contraindications: str | None = None
    interactions: str | None = None
    source_name: str | None = None
    source_reference: str | None = None
    source_published_date: str | None = None

    model_config = ConfigDict(extra="forbid")
