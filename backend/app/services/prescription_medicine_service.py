"""Ownership-scoped persistence for explicitly user-confirmed medicines."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Medicine, PrescriptionMedicine
from app.schemas.prescription_medicine import MedicineConfirmationInput
from app.services.medicine_extraction_service import (
    MedicineExtractionNotFoundError,
    extract_prescription_medicines,
)
from app.services.prescription_service import get_prescription


class MedicineConfirmationError(Exception):
    """Base class for safe medicine confirmation errors."""


class MedicineConfirmationCandidatesUnavailableError(MedicineConfirmationError):
    """The owned prescription has no usable OCR candidates."""


class MedicineCandidateInvalidError(MedicineConfirmationError):
    """A supplied candidate index is not available for this prescription."""


class MedicineConfirmationDuplicateError(MedicineConfirmationError):
    """A submitted prescription line has already been confirmed."""


class MedicineCatalogueEntryNotFoundError(MedicineConfirmationError):
    """A user-selected catalogue medicine does not exist."""


def _is_line_number_conflict(error: IntegrityError) -> bool:
    original = error.orig
    sqlstate = getattr(original, "sqlstate", None) or getattr(original, "pgcode", None)
    diagnostic = getattr(original, "diag", None)
    constraint_name = getattr(diagnostic, "constraint_name", None)
    return sqlstate == "23505" and constraint_name == "uq_prescription_medicines_line"


def confirm_prescription_medicines(
    db: Session,
    owner_user_id: UUID,
    prescription_id: UUID,
    confirmations: list[MedicineConfirmationInput],
) -> list[PrescriptionMedicine]:
    """Save only submitted confirmations after rechecking prescription ownership."""
    extraction = extract_prescription_medicines(db, owner_user_id, prescription_id)
    candidates = extraction["candidates"]
    seen_candidate_indexes: set[int] = set()
    manual_candidates: dict[int, dict] = {}
    for item in confirmations:
        if item.manual_entry:
            if item.candidate_index < len(candidates) or item.candidate_index in seen_candidate_indexes:
                raise MedicineCandidateInvalidError("Manual medicine entry is unavailable")
            seen_candidate_indexes.add(item.candidate_index)
            manual_candidates[item.candidate_index] = {
                "line_number": item.line_number,
                "source_text": None,
                "medicine_name": None,
                "dosage_form": None,
                "strength": None,
                "dosage": None,
                "frequency": None,
                "duration": None,
                "route": None,
                "additional_instructions": None,
                "candidate_status": "manual_entry",
            }
            continue

        if item.candidate_index >= len(candidates):
            raise MedicineCandidateInvalidError("Medicine candidate is unavailable")
        candidate = candidates[item.candidate_index]
        if item.line_number != candidate["line_number"]:
            raise MedicineCandidateInvalidError("Confirmation line number does not match candidate")
        if candidate["candidate_status"] != "ambiguous":
            if item.candidate_index in seen_candidate_indexes:
                raise MedicineCandidateInvalidError("A candidate cannot be confirmed more than once")
            seen_candidate_indexes.add(item.candidate_index)

    if extraction["extraction_status"] in {"ocr_unavailable", "no_candidates"} and not manual_candidates:
        raise MedicineConfirmationCandidatesUnavailableError("Medicine candidates are unavailable")

    line_numbers = [item.line_number for item in confirmations]
    existing = set(
        db.scalars(
            select(PrescriptionMedicine.line_number).where(
                PrescriptionMedicine.prescription_id == prescription_id,
                PrescriptionMedicine.line_number.in_(line_numbers),
            )
        ).all()
    )
    if existing:
        raise MedicineConfirmationDuplicateError("One or more prescription lines were already confirmed")

    requested_medicine_ids = {item.medicine_id for item in confirmations if item.medicine_id is not None}
    if requested_medicine_ids:
        available_medicine_ids = set(
            db.scalars(select(Medicine.id).where(Medicine.id.in_(requested_medicine_ids))).all()
        )
        if available_medicine_ids != requested_medicine_ids:
            raise MedicineCatalogueEntryNotFoundError("Selected catalogue medicine not found")

    prescription_profile_id = extraction.get("patient_profile_id")
    if prescription_profile_id is None:
        # Extraction output intentionally avoids returning profile identifiers;
        # re-load the prescription under the same owner scope for persistence.
        prescription = get_prescription(db, owner_user_id, prescription_id)
        if prescription is None:
            raise MedicineExtractionNotFoundError("Prescription not found")
        prescription_profile_id = prescription.patient_profile_id

    records: list[PrescriptionMedicine] = []
    for item in confirmations:
        candidate = (
            manual_candidates[item.candidate_index]
            if item.manual_entry
            else candidates[item.candidate_index]
        )
        supplied = item.model_fields_set

        def chosen(field: str):
            return getattr(item, field) if field in supplied else candidate.get(field)

        records.append(
            PrescriptionMedicine(
                id=uuid4(),
                prescription_id=prescription_id,
                patient_profile_id=prescription_profile_id,
                medicine_id=item.medicine_id,
                line_number=candidate["line_number"],
                extracted_medicine_text=candidate["source_text"],
                extracted_additional_instructions=candidate.get("additional_instructions"),
                extracted_strength=candidate.get("strength"),
                extracted_dosage_form=candidate.get("dosage_form"),
                extracted_dosage=candidate.get("dosage"),
                extracted_route=candidate.get("route"),
                extracted_frequency=candidate.get("frequency"),
                extracted_duration=candidate.get("duration"),
                verified_medicine_name=item.medicine_name,
                verified_dosage_form=chosen("dosage_form"),
                verified_strength=chosen("strength"),
                verified_dosage=chosen("dosage"),
                verified_route=chosen("route"),
                verified_frequency=chosen("frequency"),
                verified_duration=chosen("duration"),
                verified_additional_instructions=chosen("additional_instructions"),
                verification_status="verified",
                verified_by_user_id=owner_user_id,
                verified_at=datetime.now(timezone.utc),
            )
        )

    try:
        db.add_all(records)
        db.flush()
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _is_line_number_conflict(exc):
            raise MedicineConfirmationDuplicateError(
                "One or more prescription lines were already confirmed"
            ) from None
        raise
    except Exception:
        db.rollback()
        raise

    return records
