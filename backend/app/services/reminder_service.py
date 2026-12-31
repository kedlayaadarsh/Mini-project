"""Ownership-scoped scheduling for explicitly confirmed prescription medicines."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models import PatientProfile, Prescription, PrescriptionMedicine, Reminder, ReminderLog
from app.schemas.reminder import ConfirmedMedicineOption, ReminderCreate, ReminderScheduleFields, ReminderUpdate


class ReminderNotFoundError(Exception):
    """Reminder is missing or not owned by the current user."""


class ConfirmedMedicineRequiredError(Exception):
    """A reminder can only reference a user-confirmed prescription medicine."""


class ReminderConflictError(Exception):
    """Reminder state or occurrence conflicts with the requested action."""


class ReminderTimezoneError(ValueError):
    """Timezone is not recognized by the system timezone database."""


def _owned_reminder_statement(owner_id: UUID, reminder_id: UUID):
    return (
        select(Reminder)
        .join(PatientProfile, PatientProfile.id == Reminder.patient_profile_id)
        .options(selectinload(Reminder.prescription_medicine))
        .where(Reminder.id == reminder_id, PatientProfile.owner_user_id == owner_id)
    )


def get_owned_reminder(db: Session, owner_id: UUID, reminder_id: UUID) -> Reminder | None:
    return db.scalar(_owned_reminder_statement(owner_id, reminder_id))


def get_reminder_response(db: Session, owner_id: UUID, reminder_id: UUID) -> dict:
    reminder = get_owned_reminder(db, owner_id, reminder_id)
    if reminder is None:
        raise ReminderNotFoundError("Reminder not found")
    return _response(reminder)


def list_confirmed_medicines(db: Session, owner_id: UUID) -> list[ConfirmedMedicineOption]:
    """List only explicitly verified medicines from the user's own profiles."""
    rows = db.execute(
        select(PrescriptionMedicine, Prescription.id)
        .join(Prescription, Prescription.id == PrescriptionMedicine.prescription_id)
        .join(PatientProfile, PatientProfile.id == Prescription.patient_profile_id)
        .where(
            PatientProfile.owner_user_id == owner_id,
            PrescriptionMedicine.patient_profile_id == PatientProfile.id,
            PrescriptionMedicine.verification_status == "verified",
            PrescriptionMedicine.verified_medicine_name.is_not(None),
        )
        .order_by(Prescription.created_at.desc(), PrescriptionMedicine.line_number)
    ).all()
    return [
        ConfirmedMedicineOption(
            prescription_medicine_id=medicine.id,
            prescription_id=prescription_id,
            medicine_name=medicine.verified_medicine_name,
            strength=medicine.verified_strength,
            dosage=medicine.verified_dosage,
            frequency=medicine.verified_frequency,
            duration=medicine.verified_duration,
        )
        for medicine, prescription_id in rows
    ]


def _schedule_rule(payload: ReminderScheduleFields) -> dict:
    return {
        "frequency": payload.frequency,
        "times": [item.strftime("%H:%M") for item in payload.times],
        "days_of_week": payload.days_of_week,
    }


def _schedule_fields(reminder: Reminder) -> ReminderScheduleFields:
    rule = reminder.schedule_rule
    try:
        times = [time.fromisoformat(value) for value in rule.get("times", [])]
        starts_on = reminder.starts_at.astimezone(ZoneInfo(reminder.timezone)).date()
        ends_on = reminder.ends_at.astimezone(ZoneInfo(reminder.timezone)).date() if reminder.ends_at else None
        return ReminderScheduleFields(
            frequency=rule.get("frequency"),
            times=times,
            days_of_week=rule.get("days_of_week", []),
            timezone=reminder.timezone,
            starts_on=starts_on,
            ends_on=ends_on,
        )
    except ZoneInfoNotFoundError as exc:
        raise ReminderTimezoneError("Timezone is unavailable") from exc


def _next_trigger(fields: ReminderScheduleFields, *, after: datetime) -> datetime | None:
    try:
        zone = ZoneInfo(fields.timezone)
    except ZoneInfoNotFoundError as exc:
        raise ReminderTimezoneError("Timezone is unavailable") from exc
    local_after = after.astimezone(zone)
    first_day = max(local_after.date(), fields.starts_on)
    last_day = fields.ends_on or (first_day + timedelta(days=370))
    if last_day < first_day:
        return None
    for day_offset in range(min((last_day - first_day).days + 1, 371)):
        current_date = first_day + timedelta(days=day_offset)
        if fields.frequency == "weekly" and current_date.isoweekday() not in fields.days_of_week:
            continue
        for reminder_time in fields.times:
            candidate = datetime.combine(current_date, reminder_time, tzinfo=zone)
            if candidate > local_after:
                return candidate.astimezone(timezone.utc)
    return None


def _response(reminder: Reminder) -> dict:
    fields = _schedule_fields(reminder)
    medicine_name = (
        reminder.prescription_medicine.verified_medicine_name
        if reminder.prescription_medicine is not None
        else reminder.title
    )
    return {
        "id": reminder.id,
        "prescription_medicine_id": reminder.prescription_medicine_id,
        "medicine_name": medicine_name,
        "title": reminder.title,
        "frequency": fields.frequency,
        "times": fields.times,
        "days_of_week": fields.days_of_week,
        "timezone": fields.timezone,
        "starts_on": fields.starts_on,
        "ends_on": fields.ends_on,
        "next_trigger_at": reminder.next_trigger_at,
        "notes": reminder.notes,
        "status": reminder.status,
        "created_at": reminder.created_at,
        "updated_at": reminder.updated_at,
    }


def list_reminders(db: Session, owner_id: UUID, *, status_filter: str | None = None) -> list[dict]:
    statement = (
        select(Reminder)
        .join(PatientProfile, PatientProfile.id == Reminder.patient_profile_id)
        .options(selectinload(Reminder.prescription_medicine))
        .where(PatientProfile.owner_user_id == owner_id)
        .order_by(Reminder.next_trigger_at.asc().nullslast(), Reminder.created_at.desc())
    )
    if status_filter:
        statement = statement.where(Reminder.status == status_filter)
    return [_response(item) for item in db.scalars(statement).all()]


def list_today_reminders(db: Session, owner_id: UUID, *, today: date | None = None) -> list[dict]:
    records = list_reminders(db, owner_id, status_filter="active")
    return [
        item for item in records
        if item["next_trigger_at"] is not None
        and item["next_trigger_at"].astimezone(ZoneInfo(item["timezone"])).date() == (today or datetime.now(ZoneInfo(item["timezone"])).date())
    ]


def list_upcoming_reminders(db: Session, owner_id: UUID) -> list[dict]:
    now = datetime.now(timezone.utc)
    return [item for item in list_reminders(db, owner_id, status_filter="active") if item["next_trigger_at"] and item["next_trigger_at"] >= now]


def create_reminder(db: Session, owner_id: UUID, payload: ReminderCreate) -> dict:
    medicine_row = db.execute(
        select(PrescriptionMedicine, PatientProfile.id)
        .join(Prescription, Prescription.id == PrescriptionMedicine.prescription_id)
        .join(PatientProfile, PatientProfile.id == Prescription.patient_profile_id)
        .where(
            PrescriptionMedicine.id == payload.prescription_medicine_id,
            PrescriptionMedicine.patient_profile_id == PatientProfile.id,
            PatientProfile.owner_user_id == owner_id,
            PrescriptionMedicine.verification_status == "verified",
            PrescriptionMedicine.verified_medicine_name.is_not(None),
        )
    ).first()
    if medicine_row is None:
        raise ConfirmedMedicineRequiredError("A confirmed medicine on an owned prescription is required")
    medicine, profile_id = medicine_row
    try:
        zone = ZoneInfo(payload.timezone)
    except ZoneInfoNotFoundError as exc:
        raise ReminderTimezoneError("Timezone is unavailable") from exc
    fields = ReminderScheduleFields.model_validate({
        "frequency": payload.frequency,
        "times": payload.times,
        "days_of_week": payload.days_of_week,
        "timezone": payload.timezone,
        "starts_on": payload.starts_on,
        "ends_on": payload.ends_on,
    })
    next_trigger = _next_trigger(fields, after=datetime.now(timezone.utc) - timedelta(microseconds=1))
    if next_trigger is None:
        raise ValueError("No future reminder time is available in this schedule")
    start_local = datetime.combine(payload.starts_on, time.min, tzinfo=zone)
    end_local = datetime.combine(payload.ends_on, time.max, tzinfo=zone) if payload.ends_on else None
    reminder = Reminder(
        patient_profile_id=profile_id,
        prescription_medicine_id=medicine.id,
        title=payload.title or medicine.verified_medicine_name,
        schedule_rule=_schedule_rule(fields),
        timezone=payload.timezone,
        starts_at=start_local.astimezone(timezone.utc),
        ends_at=end_local.astimezone(timezone.utc) if end_local else None,
        next_trigger_at=next_trigger,
        status="active",
        notes=payload.notes,
    )
    try:
        db.add(reminder)
        db.commit()
        db.refresh(reminder)
    except Exception:
        db.rollback()
        raise
    return _response(reminder)


def update_reminder(db: Session, owner_id: UUID, reminder_id: UUID, payload: ReminderUpdate) -> dict:
    reminder = get_owned_reminder(db, owner_id, reminder_id)
    if reminder is None:
        raise ReminderNotFoundError("Reminder not found")
    changes = payload.model_dump(exclude_unset=True)
    schedule_fields = _schedule_fields(reminder)
    merged = schedule_fields.model_dump()
    for field in ("frequency", "times", "days_of_week", "timezone", "starts_on", "ends_on"):
        if field in changes:
            merged[field] = changes[field]
    fields = ReminderScheduleFields.model_validate(merged)
    next_trigger = _next_trigger(fields, after=datetime.now(timezone.utc) - timedelta(microseconds=1))
    if next_trigger is None:
        raise ValueError("No future reminder time is available in this schedule")
    zone = ZoneInfo(fields.timezone)
    reminder.schedule_rule = _schedule_rule(fields)
    reminder.timezone = fields.timezone
    reminder.starts_at = datetime.combine(fields.starts_on, time.min, tzinfo=zone).astimezone(timezone.utc)
    reminder.ends_at = datetime.combine(fields.ends_on, time.max, tzinfo=zone).astimezone(timezone.utc) if fields.ends_on else None
    reminder.next_trigger_at = next_trigger
    if "title" in changes:
        if changes["title"] is not None:
            reminder.title = changes["title"].strip()
    if "notes" in changes:
        reminder.notes = changes["notes"]
    try:
        db.commit()
        db.refresh(reminder)
    except Exception:
        db.rollback()
        raise
    return _response(reminder)


def set_reminder_status(db: Session, owner_id: UUID, reminder_id: UUID, status: Literal["active", "paused", "cancelled"]) -> dict:
    reminder = get_owned_reminder(db, owner_id, reminder_id)
    if reminder is None:
        raise ReminderNotFoundError("Reminder not found")
    if reminder.status in {"completed", "cancelled"}:
        raise ReminderConflictError("This reminder can no longer be changed")
    if status == "active":
        fields = _schedule_fields(reminder)
        reminder.next_trigger_at = _next_trigger(fields, after=datetime.now(timezone.utc) - timedelta(microseconds=1))
        if reminder.next_trigger_at is None:
            raise ReminderConflictError("This reminder schedule has ended")
    reminder.status = status
    try:
        db.commit()
        db.refresh(reminder)
    except Exception:
        db.rollback()
        raise
    return _response(reminder)


def record_medication_action(db: Session, owner_id: UUID, reminder_id: UUID, action: Literal["taken", "skipped"], *, notes: str | None = None, scheduled_for: datetime | None = None) -> tuple[dict, ReminderLog]:
    reminder = get_owned_reminder(db, owner_id, reminder_id)
    if reminder is None:
        raise ReminderNotFoundError("Reminder not found")
    if reminder.status != "active" or reminder.next_trigger_at is None:
        raise ReminderConflictError("This reminder has no active occurrence")
    expected = reminder.next_trigger_at
    if expected > datetime.now(timezone.utc):
        raise ReminderConflictError("This reminder occurrence is not due yet")
    occurrence = scheduled_for or expected
    if occurrence.tzinfo is None or occurrence.utcoffset() is None or occurrence != expected:
        raise ReminderConflictError("The requested reminder occurrence is unavailable")
    existing = db.scalar(select(ReminderLog).where(ReminderLog.reminder_id == reminder_id, ReminderLog.scheduled_for == occurrence))
    if existing is not None and existing.medication_action != "not_recorded":
        raise ReminderConflictError("This occurrence already has a medication action")
    log = existing or ReminderLog(
        reminder_id=reminder.id,
        scheduled_for=occurrence,
        notification_delivery_status="not_required",
    )
    log.medication_action = action
    log.medication_action_at = datetime.now(timezone.utc)
    log.action_recorded_by_user_id = owner_id
    log.notes = notes
    fields = _schedule_fields(reminder)
    reminder.next_trigger_at = _next_trigger(fields, after=max(datetime.now(timezone.utc), occurrence))
    if reminder.next_trigger_at is None:
        reminder.status = "completed"
    try:
        if existing is None:
            db.add(log)
        db.commit()
        db.refresh(reminder)
        db.refresh(log)
    except IntegrityError as exc:
        db.rollback()
        raise ReminderConflictError("This occurrence already has a medication action") from exc
    except Exception:
        db.rollback()
        raise
    return _response(reminder), log


def reminder_history(db: Session, owner_id: UUID, reminder_id: UUID) -> list[ReminderLog]:
    reminder = get_owned_reminder(db, owner_id, reminder_id)
    if reminder is None:
        raise ReminderNotFoundError("Reminder not found")
    return list(db.scalars(select(ReminderLog).where(ReminderLog.reminder_id == reminder_id).order_by(ReminderLog.scheduled_for.desc())).all())


def delete_reminder(db: Session, owner_id: UUID, reminder_id: UUID) -> None:
    reminder = get_owned_reminder(db, owner_id, reminder_id)
    if reminder is None:
        raise ReminderNotFoundError("Reminder not found")
    try:
        db.delete(reminder)
        db.commit()
    except Exception:
        db.rollback()
        raise
