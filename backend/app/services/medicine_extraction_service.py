"""Owned prescription medicine extraction and tentative catalogue matching."""

from __future__ import annotations

from dataclasses import asdict
from uuid import UUID

from rapidfuzz import fuzz
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai_engine.medicine_extraction import extract_medicine_candidates
from app.models import Medicine, MedicineAlias
from app.services.prescription_service import get_prescription

MATCH_THRESHOLD = 80.0
AMBIGUITY_MARGIN = 5.0


class MedicineExtractionNotFoundError(Exception):
    """The prescription does not exist or is not owned by the user."""


def _catalogue_match(name: str | None, medicines: list[Medicine], aliases: list[MedicineAlias]) -> dict:
    if not name:
        return {"status": "unmatched", "candidates": [], "confirmed": False}

    medicine_by_id = {medicine.id: medicine for medicine in medicines}
    names_by_id: dict[UUID, str] = {
        medicine.id: medicine.canonical_name for medicine in medicines
    }
    search_entries: list[tuple[str, UUID]] = []
    for medicine in medicines:
        search_entries.append((medicine.canonical_name, medicine.id))
        if medicine.brand_name:
            search_entries.append((medicine.brand_name, medicine.id))
    for alias in aliases:
        if alias.medicine_id in names_by_id:
            search_entries.append((alias.normalized_alias or alias.alias_text, alias.medicine_id))

    best_by_id: dict[UUID, float] = {}
    for candidate_name, medicine_id in search_entries:
        score = float(fuzz.ratio(name.casefold().strip(), candidate_name.casefold().strip()))
        best_by_id[medicine_id] = max(score, best_by_id.get(medicine_id, 0.0))
    ranked = sorted(best_by_id.items(), key=lambda item: (-item[1], names_by_id[item[0]].casefold()))
    if not ranked or ranked[0][1] < MATCH_THRESHOLD:
        return {"status": "unmatched", "candidates": [], "confirmed": False}

    top_score = ranked[0][1]
    close = [(medicine_id, score) for medicine_id, score in ranked if top_score - score <= AMBIGUITY_MARGIN]
    status = "ambiguous" if len(close) > 1 else "candidate"
    return {
        "status": status,
        "candidates": [
            {
                "medicine_id": medicine_id,
                "canonical_name": names_by_id[medicine_id],
                "similarity_score": round(score, 1),
                "brand_name": medicine_by_id[medicine_id].brand_name,
                "strength": medicine_by_id[medicine_id].strength,
                "dosage_form": medicine_by_id[medicine_id].dosage_form,
                "route": medicine_by_id[medicine_id].route,
            }
            for medicine_id, score in close[:3]
        ],
        "confirmed": False,
    }


def extract_prescription_medicines(
    db: Session,
    owner_user_id: UUID,
    prescription_id: UUID,
) -> dict:
    """Extract candidate fields from owned raw OCR; never writes verified data."""
    prescription = get_prescription(db, owner_user_id, prescription_id)
    if prescription is None:
        raise MedicineExtractionNotFoundError("Prescription not found")

    ocr_result = prescription.ocr_result
    raw_text = ocr_result.get("text") if isinstance(ocr_result, dict) else None
    if not isinstance(raw_text, str) or not raw_text.strip():
        return {"prescription_id": prescription.id, "extraction_status": "ocr_unavailable", "candidates": [], "verified": False}

    medicines = list(db.scalars(select(Medicine)).all())
    aliases = list(db.scalars(select(MedicineAlias)).all())
    known_names = [medicine.canonical_name for medicine in medicines]
    known_names.extend(medicine.brand_name for medicine in medicines if medicine.brand_name)
    known_names.extend(alias.normalized_alias or alias.alias_text for alias in aliases)
    extracted = extract_medicine_candidates(raw_text, known_medicine_names=known_names)

    candidates = []
    for candidate in extracted:
        payload = asdict(candidate)
        payload["uncertain_fields"] = list(candidate.uncertain_fields)
        payload["medicine_match"] = _catalogue_match(candidate.medicine_name, medicines, aliases)
        payload["verified"] = False
        candidates.append(payload)

    return {
        "prescription_id": prescription.id,
        "extraction_status": (
            "needs_review"
            if any(candidate["review_required"] for candidate in candidates)
            else "completed" if candidates else "no_candidates"
        ),
        "candidates": candidates,
        "verified": False,
    }
