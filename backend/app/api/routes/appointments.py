"""Authenticated appointment endpoints."""

from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.database.session import get_db
from app.models import User
from app.schemas.appointment import AppointmentCreate, AppointmentResponse, AppointmentUpdate
from app.services.appointment_service import (
    AppointmentNotFoundError,
    cancel_appointment,
    create_appointment,
    delete_appointment,
    get_appointment,
    list_appointments,
    update_appointment,
)

router = APIRouter(prefix="/appointments", tags=["appointments"])


@router.post("", response_model=AppointmentResponse, status_code=status.HTTP_201_CREATED)
def add_appointment(payload: AppointmentCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        return create_appointment(db, current_user.id, payload)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Internal server error") from None


@router.get("", response_model=list[AppointmentResponse])
def read_appointments(
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    q: str | None = Query(default=None, max_length=200),
    status_filter: Literal["scheduled", "completed", "cancelled"] | None = Query(default=None, alias="status"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        if date_from and date_to and date_to < date_from:
            raise HTTPException(status_code=422, detail="date_to must be on or after date_from")
        return list_appointments(db, current_user.id, limit=limit, offset=offset, query=q, status=status_filter, date_from=date_from, date_to=date_to)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Internal server error") from None


@router.get("/upcoming", response_model=list[AppointmentResponse])
def upcoming_appointments(
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    q: str | None = Query(default=None, max_length=200),
    status_filter: Literal["scheduled", "completed", "cancelled"] | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return list_appointments(db, current_user.id, limit=limit, offset=offset, period="upcoming", query=q, status=status_filter)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Internal server error") from None


@router.get("/past", response_model=list[AppointmentResponse])
def past_appointments(
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    q: str | None = Query(default=None, max_length=200),
    status_filter: Literal["scheduled", "completed", "cancelled"] | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return list_appointments(db, current_user.id, limit=limit, offset=offset, period="past", query=q, status=status_filter)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Internal server error") from None


@router.patch("/{appointment_id}/cancel", response_model=AppointmentResponse)
def cancel(appointment_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        return cancel_appointment(db, current_user.id, appointment_id)
    except AppointmentNotFoundError:
        raise HTTPException(status_code=404, detail="Appointment not found") from None
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Internal server error") from None


@router.get("/{appointment_id}", response_model=AppointmentResponse)
def read_appointment(appointment_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        appointment = get_appointment(db, current_user.id, appointment_id)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Internal server error") from None
    if appointment is None:
        raise HTTPException(status_code=404, detail="Appointment not found")
    return appointment


@router.patch("/{appointment_id}", response_model=AppointmentResponse)
def edit_appointment(appointment_id: UUID, payload: AppointmentUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        return update_appointment(db, current_user.id, appointment_id, payload)
    except AppointmentNotFoundError:
        raise HTTPException(status_code=404, detail="Appointment not found") from None
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Internal server error") from None


@router.delete("/{appointment_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_appointment(appointment_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        delete_appointment(db, current_user.id, appointment_id)
    except AppointmentNotFoundError:
        raise HTTPException(status_code=404, detail="Appointment not found") from None
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Internal server error") from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
