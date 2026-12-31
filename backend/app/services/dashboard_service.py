"""Efficient owner-scoped dashboard aggregates and recent items."""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Appointment, HealthcareDocument, PatientProfile, Prescription, Reminder
from app.services.prescription_service import list_prescriptions
from app.services.reminder_service import list_today_reminders


def dashboard_summary(db: Session, owner_id: UUID) -> dict:
    profile_ids = select(PatientProfile.id).where(PatientProfile.owner_user_id == owner_id)
    prescription_count = db.scalar(select(func.count(Prescription.id)).where(Prescription.patient_profile_id.in_(profile_ids))) or 0
    document_count = db.scalar(select(func.count(HealthcareDocument.id)).where(HealthcareDocument.patient_profile_id.in_(profile_ids))) or 0
    active_reminder_count = db.scalar(
        select(func.count(Reminder.id)).join(PatientProfile, PatientProfile.id == Reminder.patient_profile_id)
        .where(PatientProfile.owner_user_id == owner_id, Reminder.status == "active")
    ) or 0
    today = date.today()
    current_time = datetime.now().time().replace(tzinfo=None)
    from sqlalchemy import or_
    upcoming_appointment_count = db.scalar(
        select(func.count(Appointment.id)).where(
            Appointment.user_id == owner_id, Appointment.status == "scheduled",
            or_(Appointment.appointment_date > today, (Appointment.appointment_date == today) & (Appointment.appointment_time >= current_time)),
        )
    ) or 0
    recent_prescriptions = list_prescriptions(db, owner_id, limit=3, offset=0)
    recent_documents = list(db.scalars(
        select(HealthcareDocument).join(PatientProfile, PatientProfile.id == HealthcareDocument.patient_profile_id)
        .where(PatientProfile.owner_user_id == owner_id).order_by(HealthcareDocument.created_at.desc()).limit(4)
    ).all())
    upcoming = list(db.scalars(
        select(Appointment).where(
            Appointment.user_id == owner_id, Appointment.status == "scheduled",
            or_(Appointment.appointment_date > today, (Appointment.appointment_date == today) & (Appointment.appointment_time >= current_time)),
        )
        .order_by(Appointment.appointment_date, Appointment.appointment_time).limit(5)
    ).all())
    return {
        "prescription_count": int(prescription_count),
        "active_reminder_count": int(active_reminder_count),
        "upcoming_appointment_count": int(upcoming_appointment_count),
        "document_count": int(document_count),
        "today_reminders": list_today_reminders(db, owner_id),
        "upcoming_appointments": upcoming,
        "recent_prescriptions": recent_prescriptions,
        "recent_documents": recent_documents,
    }
