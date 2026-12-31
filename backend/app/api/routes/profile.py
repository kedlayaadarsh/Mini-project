"""Current authenticated user and self-patient profile operations."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.database.session import get_db
from app.models import PatientProfile, User
from app.schemas.profile import ProfileResponse, ProfileUpdate
from app.services.patient_service import ensure_self_patient_profile

router = APIRouter(prefix="/profile", tags=["profile"])


def _response(user: User, profile: PatientProfile) -> ProfileResponse:
    return ProfileResponse(
        id=user.id, email=user.email, display_name=user.display_name,
        is_active=user.is_active, created_at=user.created_at,
        patient_profile=profile,
    )


@router.get("", response_model=ProfileResponse)
def read_profile(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        profile = ensure_self_patient_profile(db, current_user)
        return _response(current_user, profile)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Internal server error") from None


@router.patch("", response_model=ProfileResponse)
def update_profile(payload: ProfileUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        profile = ensure_self_patient_profile(db, current_user)
        changes = payload.model_dump(exclude_unset=True)
        if "display_name" in changes:
            current_user.display_name = changes["display_name"]
            profile.display_name = changes["display_name"]
        if "date_of_birth" in changes:
            profile.date_of_birth = changes["date_of_birth"]
        db.commit()
        db.refresh(current_user)
        db.refresh(profile)
        return _response(current_user, profile)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Internal server error") from None
