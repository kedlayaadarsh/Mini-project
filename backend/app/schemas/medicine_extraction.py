"""Response schemas for unverified prescription medicine candidates."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class MedicineMatchCandidate(BaseModel):
    """Tentative RapidFuzz string similarity; not a match probability."""

    medicine_id: UUID
    canonical_name: str
    similarity_score: float = Field(ge=0, le=100)
    brand_name: str | None = None
    strength: str | None = None
    dosage_form: str | None = None
    route: str | None = None

    model_config = ConfigDict(extra="forbid")


class MedicineCatalogueMatch(BaseModel):
    status: str
    candidates: list[MedicineMatchCandidate] = Field(default_factory=list)
    confirmed: bool = False

    model_config = ConfigDict(extra="forbid")


class MedicineExtractionCandidate(BaseModel):
    line_number: int = Field(ge=1, strict=True)
    source_text: str
    medicine_name: str | None
    strength: str | None
    dosage_form: str | None = None
    dosage: str | None
    frequency: str | None
    duration: str | None
    route: str | None
    additional_instructions: str | None
    uncertain_fields: list[str]
    medicine_match: MedicineCatalogueMatch
    candidate_status: str = "extracted"
    review_required: bool = False
    verified: bool = False

    model_config = ConfigDict(extra="forbid")


class MedicineExtractionResponse(BaseModel):
    prescription_id: UUID
    extraction_status: str
    candidates: list[MedicineExtractionCandidate] = Field(default_factory=list)
    verified: bool = False
    review_notice: str = "Review each candidate against the original prescription before confirming."

    model_config = ConfigDict(extra="forbid")
