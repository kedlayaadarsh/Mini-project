"""Build a paginated timeline from the user's existing owned healthcare records."""

from datetime import date, datetime, time, timedelta, timezone
from uuid import UUID

from sqlalchemy import DateTime, String, cast, func, literal, or_, select, union_all
from sqlalchemy.orm import Session

from app.models import Appointment, HealthcareDocument, HealthcareRecord, PatientProfile, Prescription, PrescriptionMedicine, Reminder, ReminderLog


def list_health_records(
    db: Session, owner_id: UUID, *, limit: int, offset: int,
    query: str | None = None, record_type: str | None = None,
    date_from: date | None = None, date_to: date | None = None,
) -> list[dict]:
    owned_profiles = select(PatientProfile.id).where(PatientProfile.owner_user_id == owner_id)
    p = select(
        cast(Prescription.id, String).label("id"), literal("prescription").label("record_type"),
        literal("Prescription").label("title"), Prescription.created_at.label("occurred_at"),
        Prescription.prescriber_name.label("summary"),
        (literal("/prescriptions/") + cast(Prescription.id, String)).label("href"),
    ).where(Prescription.patient_profile_id.in_(owned_profiles))
    pm = select(
        cast(PrescriptionMedicine.id, String), literal("medicine"),
        PrescriptionMedicine.verified_medicine_name, PrescriptionMedicine.verified_at,
        PrescriptionMedicine.verified_dosage, (literal("/prescriptions/") + cast(PrescriptionMedicine.prescription_id, String)),
    ).join(PatientProfile, PatientProfile.id == PrescriptionMedicine.patient_profile_id).where(
        PatientProfile.owner_user_id == owner_id, PrescriptionMedicine.verification_status == "verified",
        PrescriptionMedicine.verified_medicine_name.is_not(None),
    )
    r = select(
        cast(Reminder.id, String), literal("reminder"), Reminder.title, Reminder.created_at,
        Reminder.status, literal("/medicine-reminders"),
    ).join(PatientProfile, PatientProfile.id == Reminder.patient_profile_id).where(PatientProfile.owner_user_id == owner_id)
    rl = select(
        cast(ReminderLog.id, String), literal("reminder_action"), Reminder.title,
        ReminderLog.medication_action_at, ReminderLog.medication_action,
        literal("/medicine-reminders"),
    ).join(Reminder, Reminder.id == ReminderLog.reminder_id).join(PatientProfile, PatientProfile.id == Reminder.patient_profile_id).where(
        PatientProfile.owner_user_id == owner_id, ReminderLog.medication_action.in_(["taken", "skipped"])
    )
    a = select(
        cast(Appointment.id, String), literal("appointment"), Appointment.facility_name,
        cast(Appointment.appointment_date + Appointment.appointment_time, DateTime(timezone=True)),
        Appointment.visit_purpose, (literal("/appointments/") + cast(Appointment.id, String)),
    ).where(Appointment.user_id == owner_id)
    d = select(
        cast(HealthcareDocument.id, String), literal("document"),
        HealthcareDocument.title, HealthcareDocument.created_at,
        HealthcareDocument.document_type, literal("/medical-documents"),
    ).join(PatientProfile, PatientProfile.id == HealthcareDocument.patient_profile_id).where(PatientProfile.owner_user_id == owner_id)
    hr = select(
        cast(HealthcareRecord.id, String), literal("healthcare_record"), HealthcareRecord.title,
        func.coalesce(HealthcareRecord.occurred_at, HealthcareRecord.created_at), HealthcareRecord.record_type, literal("/health-records"),
    ).join(PatientProfile, PatientProfile.id == HealthcareRecord.patient_profile_id).where(PatientProfile.owner_user_id == owner_id)
    timeline = union_all(p, pm, r, rl, a, d, hr).subquery("timeline")
    statement = select(timeline)
    if record_type:
        statement = statement.where(timeline.c.record_type == record_type)
    if query and query.strip():
        pattern = f"%{query.strip()}%"
        statement = statement.where(or_(timeline.c.title.ilike(pattern), timeline.c.summary.ilike(pattern)))
    if date_from:
        statement = statement.where(timeline.c.occurred_at >= datetime.combine(date_from, time.min, timezone.utc))
    if date_to:
        statement = statement.where(timeline.c.occurred_at < datetime.combine(date_to + timedelta(days=1), time.min, timezone.utc))
    rows = db.execute(statement.order_by(timeline.c.occurred_at.desc().nullslast(), timeline.c.id).limit(limit).offset(offset)).mappings().all()
    return [dict(row) for row in rows]
