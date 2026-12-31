"""Authenticated appointment CRUD with owner-scoped queries."""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import Appointment
from app.schemas.appointment import AppointmentCreate, AppointmentUpdate


class AppointmentNotFoundError(Exception):
    """Appointment is missing or not owned by the current user."""


def _owned_query(owner_id: UUID, appointment_id: UUID):
    return select(Appointment).where(Appointment.id == appointment_id, Appointment.user_id == owner_id)


def list_appointments(db: Session, owner_id: UUID, *, limit: int, offset: int, period: str | None = None, query: str | None = None, status: str | None = None, date_from: date | None = None, date_to: date | None = None) -> list[Appointment]:
    statement = select(Appointment).where(Appointment.user_id == owner_id)
    current_date = date.today()
    if period == "upcoming":
        statement = statement.where(Appointment.appointment_date >= current_date, Appointment.status == "scheduled")
    elif period == "past":
        statement = statement.where(or_(Appointment.appointment_date < current_date, Appointment.status.in_(["completed", "cancelled"])))
    if status:
        statement = statement.where(Appointment.status == status)
    if date_from:
        statement = statement.where(Appointment.appointment_date >= date_from)
    if date_to:
        statement = statement.where(Appointment.appointment_date <= date_to)
    if query and query.strip():
        pattern = f"%{query.strip()}%"
        statement = statement.where(or_(Appointment.facility_name.ilike(pattern), Appointment.doctor_name.ilike(pattern), Appointment.address.ilike(pattern), Appointment.visit_purpose.ilike(pattern)))
    statement = statement.order_by(Appointment.appointment_date.asc(), Appointment.appointment_time.asc(), Appointment.created_at.desc()).limit(limit).offset(offset)
    return list(db.scalars(statement).all())


def get_appointment(db: Session, owner_id: UUID, appointment_id: UUID) -> Appointment | None:
    return db.scalar(_owned_query(owner_id, appointment_id))


def create_appointment(db: Session, owner_id: UUID, payload: AppointmentCreate) -> Appointment:
    appointment = Appointment(user_id=owner_id, **payload.model_dump())
    try:
        db.add(appointment)
        db.commit()
        db.refresh(appointment)
    except Exception:
        db.rollback()
        raise
    return appointment


def update_appointment(db: Session, owner_id: UUID, appointment_id: UUID, payload: AppointmentUpdate) -> Appointment:
    appointment = get_appointment(db, owner_id, appointment_id)
    if appointment is None:
        raise AppointmentNotFoundError("Appointment not found")
    changes = payload.model_dump(exclude_unset=True)
    if {"appointment_date", "appointment_time"}.intersection(payload.model_fields_set):
        target_date = changes.get("appointment_date", appointment.appointment_date)
        target_time = changes.get("appointment_time", appointment.appointment_time)
        current_time = datetime.now().time().replace(tzinfo=None)
        if target_date < date.today() or (target_date == date.today() and target_time.replace(tzinfo=None) <= current_time):
            raise ValueError("appointment_date cannot be in the past")
    for field, value in changes.items():
        setattr(appointment, field, value)
    try:
        db.commit()
        db.refresh(appointment)
    except Exception:
        db.rollback()
        raise
    return appointment


def cancel_appointment(db: Session, owner_id: UUID, appointment_id: UUID) -> Appointment:
    appointment = get_appointment(db, owner_id, appointment_id)
    if appointment is None:
        raise AppointmentNotFoundError("Appointment not found")
    if appointment.status != "scheduled":
        raise ValueError("Only scheduled appointments can be cancelled")
    appointment.status = "cancelled"
    try:
        db.commit()
        db.refresh(appointment)
    except Exception:
        db.rollback()
        raise
    return appointment


def delete_appointment(db: Session, owner_id: UUID, appointment_id: UUID) -> None:
    appointment = get_appointment(db, owner_id, appointment_id)
    if appointment is None:
        raise AppointmentNotFoundError("Appointment not found")
    try:
        db.delete(appointment)
        db.commit()
    except Exception:
        db.rollback()
        raise
