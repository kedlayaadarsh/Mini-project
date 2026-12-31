"""Ownership-scoped patient profile database operations."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import PatientProfile, User
from app.schemas.patient import PatientProfileCreate, PatientProfileUpdate

SELF_PROFILE_LABEL = "self"
SELF_PROFILE_UNIQUE_INDEX_NAME = "uq_patient_profiles_self_owner"


def create_self_patient_profile_record(owner: User) -> PatientProfile:
    """Build the account owner's profile using only existing account data."""
    return PatientProfile(
        owner=owner,
        display_name=owner.display_name or "My profile",
        relationship_label=SELF_PROFILE_LABEL,
    )


def _is_self_profile_conflict(error: IntegrityError) -> bool:
    original = error.orig
    sqlstate = getattr(original, "sqlstate", None) or getattr(original, "pgcode", None)
    diagnostic = getattr(original, "diag", None)
    constraint_name = getattr(diagnostic, "constraint_name", None)
    return sqlstate == "23505" and constraint_name == SELF_PROFILE_UNIQUE_INDEX_NAME


def ensure_self_patient_profile(db: Session, owner: User) -> PatientProfile:
    """Return the owner's self profile, creating it safely if it is missing."""
    statement = select(PatientProfile).where(
        PatientProfile.owner_user_id == owner.id,
        PatientProfile.relationship_label == SELF_PROFILE_LABEL,
    )
    existing = db.scalar(statement)
    if existing is not None:
        return existing

    profile = create_self_patient_profile_record(owner)
    db.add(profile)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _is_self_profile_conflict(exc):
            existing = db.scalar(statement)
            if existing is not None:
                return existing
        raise
    except Exception:
        db.rollback()
        raise

    db.refresh(profile)
    return profile


def create_patient_profile(
    db: Session,
    owner_user_id: UUID,
    profile_data: PatientProfileCreate,
) -> PatientProfile:
    """Create a profile owned by the authenticated user."""
    profile = PatientProfile(owner_user_id=owner_user_id, **profile_data.model_dump())
    try:
        db.add(profile)
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(profile)
    return profile


def list_patient_profiles(db: Session, owner_user_id: UUID) -> list[PatientProfile]:
    """Return only profiles owned by the authenticated user."""
    statement = (
        select(PatientProfile)
        .where(PatientProfile.owner_user_id == owner_user_id)
        .order_by(PatientProfile.created_at.desc())
    )
    return list(db.scalars(statement).all())


def get_patient_profile(
    db: Session,
    owner_user_id: UUID,
    profile_id: UUID,
) -> PatientProfile | None:
    """Return an owned profile, or None for missing and non-owned IDs."""
    statement = select(PatientProfile).where(
        PatientProfile.id == profile_id,
        PatientProfile.owner_user_id == owner_user_id,
    )
    return db.scalar(statement)


def update_patient_profile(
    db: Session,
    owner_user_id: UUID,
    profile_id: UUID,
    profile_data: PatientProfileUpdate,
) -> PatientProfile | None:
    """Update an owned profile, or return None when it is not owned/found."""
    profile = get_patient_profile(db, owner_user_id, profile_id)
    if profile is None:
        return None

    for field, value in profile_data.model_dump(exclude_unset=True).items():
        setattr(profile, field, value)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(profile)
    return profile


def delete_patient_profile(db: Session, owner_user_id: UUID, profile_id: UUID) -> bool:
    """Delete an owned profile; return False for missing or non-owned IDs."""
    profile = get_patient_profile(db, owner_user_id, profile_id)
    if profile is None:
        return False

    try:
        db.delete(profile)
        db.commit()
        return True
    except Exception:
        db.rollback()
        raise
