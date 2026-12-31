"""Service tests for workspace ownership and transaction boundaries."""

import io
import tempfile
import unittest
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock
from uuid import uuid4

from sqlalchemy.dialects import postgresql
from PIL import Image

from app.models import Appointment, HealthcareDocument, Reminder
from app.schemas.appointment import AppointmentCreate
from app.schemas.document import HealthcareDocumentUpdate
from app.schemas.reminder import ReminderCreate
from app.services import appointment_service, document_service, health_record_service, reminder_service
from app.services.reminder_service import ConfirmedMedicineRequiredError, ReminderConflictError


class WorkspaceServiceTests(unittest.TestCase):
    def test_appointment_query_is_scoped_to_owner(self):
        db = MagicMock()
        owner_id, appointment_id = uuid4(), uuid4()
        appointment_service.get_appointment(db, owner_id, appointment_id)
        statement = db.scalar.call_args.args[0]
        compiled = statement.compile(dialect=postgresql.dialect())
        self.assertIn("appointments.user_id", str(compiled))
        self.assertIn(owner_id, compiled.params.values())
        self.assertIn(appointment_id, compiled.params.values())

    def test_document_lookup_is_scoped_to_owner_and_profile_join(self):
        db = MagicMock()
        owner_id, document_id = uuid4(), uuid4()
        document_service.get_document(db, owner_id, document_id)
        compiled = db.scalar.call_args.args[0].compile(dialect=postgresql.dialect())
        self.assertIn("healthcare_documents.patient_profile_id", str(compiled))
        self.assertIn("patient_profiles.owner_user_id", str(compiled))
        self.assertIn(owner_id, compiled.params.values())
        self.assertIn(document_id, compiled.params.values())

    def test_unconfirmed_medicine_cannot_create_reminder(self):
        db = MagicMock()
        db.execute.return_value.first.return_value = None
        payload = ReminderCreate(
            prescription_medicine_id=uuid4(), frequency="daily", times=[time(9),],
            timezone="UTC", starts_on=date.today(),
        )
        with self.assertRaises(ConfirmedMedicineRequiredError):
            reminder_service.create_reminder(db, uuid4(), payload)
        db.commit.assert_not_called()

    def test_reminder_creation_preserves_owner_profile_and_safe_schedule(self):
        db = MagicMock()
        medicine = MagicMock()
        medicine.id = uuid4()
        medicine.verified_medicine_name = "Verified medicine"
        profile_id = uuid4()
        db.execute.return_value.first.return_value = (medicine, profile_id)
        payload = ReminderCreate(
            prescription_medicine_id=medicine.id, frequency="daily", times=[time(23, 59)],
            timezone="UTC", starts_on=date.today(), title="  My schedule  ",
        )
        result = reminder_service.create_reminder(db, uuid4(), payload)
        created = db.add.call_args.args[0]
        self.assertIsInstance(created, Reminder)
        self.assertEqual(created.patient_profile_id, profile_id)
        self.assertEqual(created.title, "My schedule")
        self.assertEqual(result["status"], "active")

    def test_expired_reminder_resume_does_not_dirty_status(self):
        db = MagicMock()
        reminder = MagicMock(spec=Reminder)
        reminder.status = "paused"
        reminder.schedule_rule = {"frequency": "daily", "times": ["08:00"], "days_of_week": []}
        reminder.timezone = "UTC"
        reminder.starts_at = datetime.now(timezone.utc) - timedelta(days=3)
        reminder.ends_at = datetime.now(timezone.utc) - timedelta(days=1)
        db.scalar.return_value = reminder
        with self.assertRaises(ReminderConflictError):
            reminder_service.set_reminder_status(db, uuid4(), uuid4(), "active")
        self.assertEqual(reminder.status, "paused")
        db.commit.assert_not_called()

    def test_health_record_union_has_owner_scoped_queries_and_pagination(self):
        db = MagicMock()
        db.execute.return_value.mappings.return_value.all.return_value = []
        owner_id = uuid4()
        self.assertEqual(health_record_service.list_health_records(db, owner_id, limit=12, offset=6), [])
        statement = db.execute.call_args.args[0]
        compiled = statement.compile(dialect=postgresql.dialect())
        sql = str(compiled)
        self.assertIn("prescriptions", sql)
        self.assertIn("healthcare_documents", sql)
        self.assertIn("patient_profiles.owner_user_id", sql)
        self.assertIn(12, compiled.params.values())
        self.assertIn(6, compiled.params.values())

    def test_document_commit_failure_rolls_back_and_removes_private_file(self):
        db = MagicMock()
        profile_id, owner_id = uuid4(), uuid4()
        db.scalar.return_value = profile_id
        db.commit.side_effect = RuntimeError("database unavailable")
        buffer = io.BytesIO()
        Image.new("RGB", (2, 2), "white").save(buffer, format="PNG")
        content = buffer.getvalue()
        with tempfile.TemporaryDirectory() as temporary:
            storage = Path(temporary)
            with self.assertRaises(RuntimeError):
                document_service.create_document(db, owner_id, profile_id, "file.png", content, document_type="other", storage_dir=storage)
            self.assertEqual(list(storage.iterdir()), [])
        db.rollback.assert_called_once()

    def test_empty_update_schemas_are_rejected(self):
        with self.assertRaises(ValueError):
            HealthcareDocumentUpdate()
        with self.assertRaises(ValueError):
            from app.schemas.appointment import AppointmentUpdate
            AppointmentUpdate()
