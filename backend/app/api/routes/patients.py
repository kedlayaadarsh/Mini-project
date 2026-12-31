"""Patient profile CRUD routes."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.database.session import get_db
from app.models import User
from app.schemas.patient import PatientProfileCreate, PatientProfileResponse, PatientProfileUpdate
from app.services.patient_service import (
    create_patient_profile,
    delete_patient_profile,
    get_patient_profile,
    list_patient_profiles,
    update_patient_profile,
)

router = APIRouter(prefix="/patients", tags=["patients"])


@router.post("", response_model=PatientProfileResponse, status_code=status.HTTP_201_CREATED)
def create_profile(
    profile_data: PatientProfileCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PatientProfileResponse:
    try:
        return create_patient_profile(db, current_user.id, profile_data)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Internal server error") from None


@router.get("", response_model=list[PatientProfileResponse])
def list_profiles(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[PatientProfileResponse]:
    try:
        return list_patient_profiles(db, current_user.id)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Internal server error") from None


@router.get("/{profile_id}", response_model=PatientProfileResponse)
def read_profile(
    profile_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PatientProfileResponse:
    try:
        profile = get_patient_profile(db, current_user.id, profile_id)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Internal server error") from None
    if profile is None:
        raise HTTPException(status_code=404, detail="Patient profile not found")
    return profile


@router.patch("/{profile_id}", response_model=PatientProfileResponse)
def edit_profile(
    profile_id: UUID,
    profile_data: PatientProfileUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PatientProfileResponse:
    try:
        profile = update_patient_profile(db, current_user.id, profile_id, profile_data)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Internal server error") from None
    if profile is None:
        raise HTTPException(status_code=404, detail="Patient profile not found")
    return profile


@router.delete("/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_profile(
    profile_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    try:
        deleted = delete_patient_profile(db, current_user.id, profile_id)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Internal server error") from None
    if not deleted:
        raise HTTPException(status_code=404, detail="Patient profile not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
