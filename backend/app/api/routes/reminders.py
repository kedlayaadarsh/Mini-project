"""Authenticated APIs for user-managed medication reminders."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.database.session import get_db
from app.models import User
from app.schemas.reminder import ConfirmedMedicineOption, ReminderActionInput, ReminderCreate, ReminderLogResponse, ReminderResponse, ReminderUpdate
from app.services.reminder_service import (
    ConfirmedMedicineRequiredError,
    ReminderConflictError,
    ReminderNotFoundError,
    ReminderTimezoneError,
    create_reminder,
    delete_reminder,
    list_reminders,
    list_confirmed_medicines,
    list_today_reminders,
    list_upcoming_reminders,
    record_medication_action,
    reminder_history,
    get_reminder_response,
    set_reminder_status,
    update_reminder,
)

router = APIRouter(prefix="/reminders", tags=["reminders"])


def _database_error() -> HTTPException:
    return HTTPException(status_code=500, detail="Internal server error")


@router.get("", response_model=list[ReminderResponse])
def read_reminders(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        return list_reminders(db, current_user.id)
    except SQLAlchemyError:
        raise _database_error() from None


@router.get("/today", response_model=list[ReminderResponse])
def read_today_reminders(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        return list_today_reminders(db, current_user.id)
    except SQLAlchemyError:
        raise _database_error() from None


@router.get("/upcoming", response_model=list[ReminderResponse])
def read_upcoming_reminders(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        return list_upcoming_reminders(db, current_user.id)
    except SQLAlchemyError:
        raise _database_error() from None


@router.get("/eligible-medicines", response_model=list[ConfirmedMedicineOption])
def read_eligible_medicines(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        return list_confirmed_medicines(db, current_user.id)
    except SQLAlchemyError:
        raise _database_error() from None


@router.post("", response_model=ReminderResponse, status_code=status.HTTP_201_CREATED)
def add_reminder(payload: ReminderCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        return create_reminder(db, current_user.id, payload)
    except ConfirmedMedicineRequiredError:
        raise HTTPException(status_code=404, detail="Confirmed medicine not found") from None
    except (ValueError, ReminderTimezoneError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except SQLAlchemyError:
        raise _database_error() from None


@router.get("/{reminder_id}/history", response_model=list[ReminderLogResponse])
def read_reminder_history(reminder_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        return reminder_history(db, current_user.id, reminder_id)
    except ReminderNotFoundError:
        raise HTTPException(status_code=404, detail="Reminder not found") from None
    except SQLAlchemyError:
        raise _database_error() from None


@router.patch("/{reminder_id}/pause", response_model=ReminderResponse)
def pause_reminder(reminder_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        return set_reminder_status(db, current_user.id, reminder_id, "paused")
    except ReminderNotFoundError:
        raise HTTPException(status_code=404, detail="Reminder not found") from None
    except ReminderConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except SQLAlchemyError:
        raise _database_error() from None


@router.patch("/{reminder_id}/resume", response_model=ReminderResponse)
def resume_reminder(reminder_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        return set_reminder_status(db, current_user.id, reminder_id, "active")
    except ReminderNotFoundError:
        raise HTTPException(status_code=404, detail="Reminder not found") from None
    except ReminderConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except SQLAlchemyError:
        raise _database_error() from None


def _mark_action(reminder_id: UUID, payload: ReminderActionInput, db: Session, current_user: User, action: Literal["taken", "skipped"]):
    try:
        result, _ = record_medication_action(
            db, current_user.id, reminder_id, action, notes=payload.notes, scheduled_for=payload.scheduled_for
        )
        return result
    except ReminderNotFoundError:
        raise HTTPException(status_code=404, detail="Reminder not found") from None
    except ReminderConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except SQLAlchemyError:
        raise _database_error() from None


@router.post("/{reminder_id}/mark-taken", response_model=ReminderResponse)
def mark_taken(reminder_id: UUID, payload: ReminderActionInput, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return _mark_action(reminder_id, payload, db, current_user, "taken")


@router.post("/{reminder_id}/mark-skipped", response_model=ReminderResponse)
def mark_skipped(reminder_id: UUID, payload: ReminderActionInput, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return _mark_action(reminder_id, payload, db, current_user, "skipped")


@router.get("/{reminder_id}", response_model=ReminderResponse)
def read_reminder(reminder_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        return get_reminder_response(db, current_user.id, reminder_id)
    except ReminderNotFoundError:
        raise HTTPException(status_code=404, detail="Reminder not found") from None
    except SQLAlchemyError:
        raise _database_error() from None
@router.patch("/{reminder_id}", response_model=ReminderResponse)
def edit_reminder(reminder_id: UUID, payload: ReminderUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        return update_reminder(db, current_user.id, reminder_id, payload)
    except ReminderNotFoundError:
        raise HTTPException(status_code=404, detail="Reminder not found") from None
    except (ValueError, ReminderTimezoneError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except SQLAlchemyError:
        raise _database_error() from None


@router.delete("/{reminder_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_reminder(reminder_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        delete_reminder(db, current_user.id, reminder_id)
    except ReminderNotFoundError:
        raise HTTPException(status_code=404, detail="Reminder not found") from None
    except SQLAlchemyError:
        raise _database_error() from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
