"""Actual aggregate dashboard data."""

from pydantic import BaseModel

from app.schemas.prescription import PrescriptionResponse
from app.schemas.reminder import ReminderResponse
from app.schemas.appointment import AppointmentResponse
from app.schemas.document import HealthcareDocumentResponse


class DashboardSummary(BaseModel):
    prescription_count: int
    active_reminder_count: int
    upcoming_appointment_count: int
    document_count: int
    today_reminders: list[ReminderResponse]
    upcoming_appointments: list[AppointmentResponse]
    recent_prescriptions: list[PrescriptionResponse]
    recent_documents: list[HealthcareDocumentResponse]
