from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import unittest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.models import Prescription
from app.schemas.prescription_medicine import MedicineConfirmationInput, MedicineConfirmationRequest
from app.services.medicine_extraction_service import MedicineExtractionNotFoundError
from app.services.prescription_medicine_service import (
    MedicineCandidateInvalidError,
    MedicineConfirmationDuplicateError,
    confirm_prescription_medicines,
)


def confirmation(*, candidate_index=0, line_number=1, **overrides):
    values = {
        "candidate_index": candidate_index,
        "line_number": line_number,
        "confirmed": True,
        "medicine_name": "Corrected medicine",
    }
    values.update(overrides)
    return MedicineConfirmationInput(**values)


class PrescriptionMedicineServiceTests(unittest.TestCase):
    def setUp(self):
        self.db = MagicMock()
        self.db.scalars.return_value.all.return_value = []
        self.owner_id = uuid4()
        self.prescription_id = uuid4()
        self.profile_id = uuid4()
        self.prescription = Prescription(
            id=self.prescription_id,
            patient_profile_id=self.profile_id,
            ocr_result={"text": "OCR remains unchanged"},
            verification_status="pending",
            verified_at=None,
        )
        self.extraction = {
            "prescription_id": self.prescription_id,
            "extraction_status": "needs_review",
            "candidates": [
                {
                    "line_number": 1,
                    "source_text": "OCR drug 500 mg 1 tablet daily",
                    "medicine_name": "OCR drug",
                    "strength": "500 mg",
                    "dosage_form": "tablet",
                    "dosage": "1 tablet",
                    "frequency": "daily",
                    "duration": None,
                    "route": None,
                    "additional_instructions": "after food",
                    "candidate_status": "extracted",
                    "review_required": True,
                },
                {
                    "line_number": 2,
                    "source_text": "Second OCR line",
                    "medicine_name": "Second OCR line",
                    "strength": None,
                    "dosage": None,
                    "frequency": None,
                    "duration": None,
                    "route": None,
                    "additional_instructions": None,
                    "candidate_status": "extracted",
                    "review_required": True,
                },
            ],
        }
        self.extraction_patch = patch(
            "app.services.prescription_medicine_service.extract_prescription_medicines",
            return_value=self.extraction,
        )
        self.extraction_mock = self.extraction_patch.start()
        self.prescription_patch = patch(
            "app.services.prescription_medicine_service.get_prescription",
            return_value=self.prescription,
        )
        self.prescription_patch.start()

    def tearDown(self):
        self.extraction_patch.stop()
        self.prescription_patch.stop()

    def save(self, *items):
        return confirm_prescription_medicines(
            self.db,
            self.owner_id,
            self.prescription_id,
            list(items),
        )

    def test_only_explicit_confirmation_saves_corrected_verified_fields(self):
        record = self.save(
            confirmation(
                medicine_name="User corrected name",
                strength="250 mg",
                dosage="2 tablets",
                additional_instructions="with food",
            )
        )[0]

        self.assertEqual(record.patient_profile_id, self.profile_id)
        self.assertEqual(record.extracted_medicine_text, "OCR drug 500 mg 1 tablet daily")
        self.assertEqual(record.extracted_strength, "500 mg")
        self.assertEqual(record.verified_medicine_name, "User corrected name")
        self.assertEqual(record.verified_strength, "250 mg")
        self.assertEqual(record.extracted_dosage_form, "tablet")
        self.assertEqual(record.verified_dosage_form, "tablet")
        self.assertEqual(record.verified_dosage, "2 tablets")
        self.assertEqual(record.verified_additional_instructions, "with food")
        self.assertEqual(record.verification_status, "verified")
        self.assertEqual(record.verified_by_user_id, self.owner_id)
        self.assertIsNotNone(record.verified_at)
        self.db.add_all.assert_called_once()
        self.db.flush.assert_called_once()
        self.db.commit.assert_called_once()
        self.assertEqual(self.prescription.ocr_result, {"text": "OCR remains unchanged"})
        self.assertEqual(self.prescription.verification_status, "pending")

    def test_user_entered_medicine_can_be_confirmed_when_extraction_has_no_candidates(self):
        self.extraction.update({"extraction_status": "no_candidates", "candidates": []})

        record = self.save(
            confirmation(
                candidate_index=0,
                line_number=4,
                manual_entry=True,
                medicine_name="User-entered name",
                strength="User-entered strength",
                frequency=None,
            )
        )[0]

        self.assertEqual(record.line_number, 4)
        self.assertIsNone(record.extracted_medicine_text)
        self.assertIsNone(record.extracted_strength)
        self.assertEqual(record.verified_medicine_name, "User-entered name")
        self.assertEqual(record.verified_strength, "User-entered strength")
        self.assertIsNone(record.verified_frequency)
        self.assertEqual(self.prescription.ocr_result, {"text": "OCR remains unchanged"})
        self.db.commit.assert_called_once()

    def test_no_candidates_still_rejects_non_manual_confirmation(self):
        self.extraction.update({"extraction_status": "no_candidates", "candidates": []})

        with self.assertRaises(MedicineCandidateInvalidError):
            self.save(confirmation(candidate_index=0, line_number=1))

        self.db.add_all.assert_not_called()
        self.db.commit.assert_not_called()

    def test_omitted_correction_fields_keep_only_extracted_values(self):
        record = self.save(confirmation())[0]

        self.assertEqual(record.verified_strength, "500 mg")
        self.assertEqual(record.verified_dosage, "1 tablet")
        self.assertEqual(record.verified_additional_instructions, "after food")

    def test_explicit_null_clears_uncertain_extracted_field(self):
        record = self.save(confirmation(strength=None))[0]

        self.assertIsNone(record.verified_strength)

    def test_corrected_dosage_form_is_saved_separately_from_extracted_form(self):
        record = self.save(confirmation(dosage_form="capsule"))[0]

        self.assertEqual(record.extracted_dosage_form, "tablet")
        self.assertEqual(record.verified_dosage_form, "capsule")

    def test_multiple_confirmed_medicines_are_saved_in_one_transaction(self):
        records = self.save(
            confirmation(candidate_index=0, line_number=1, medicine_name="Medicine one"),
            confirmation(candidate_index=1, line_number=2, medicine_name="Medicine two"),
        )

        self.assertEqual(len(records), 2)
        self.assertEqual([record.line_number for record in records], [1, 2])
        self.db.commit.assert_called_once()

    def test_duplicate_existing_line_is_rejected_without_commit(self):
        self.db.scalars.return_value.all.return_value = [1]

        with self.assertRaises(MedicineConfirmationDuplicateError):
            self.save(confirmation(line_number=1))

        self.db.add_all.assert_not_called()
        self.db.commit.assert_not_called()

    def test_database_line_uniqueness_race_is_reported_as_duplicate_and_rolled_back(self):
        original = SimpleNamespace(
            sqlstate="23505",
            diag=SimpleNamespace(constraint_name="uq_prescription_medicines_line"),
        )
        self.db.commit.side_effect = IntegrityError("insert", {}, original)

        with self.assertRaises(MedicineConfirmationDuplicateError):
            self.save(confirmation())

        self.db.rollback.assert_called_once()

    def test_candidate_index_must_exist(self):
        with self.assertRaises(MedicineCandidateInvalidError):
            self.save(confirmation(candidate_index=99))

    def test_confirmation_line_number_must_match_the_returned_candidate(self):
        with self.assertRaises(MedicineCandidateInvalidError):
            self.save(confirmation(line_number=2))

        self.db.add_all.assert_not_called()
        self.db.commit.assert_not_called()

    def test_confirmation_persists_the_candidate_source_line(self):
        record = self.save(confirmation(line_number=1))[0]

        self.assertEqual(record.line_number, self.extraction["candidates"][0]["line_number"])

    def test_non_owned_prescription_is_rejected(self):
        self.extraction_mock.side_effect = MedicineExtractionNotFoundError()

        with self.assertRaises(MedicineExtractionNotFoundError):
            self.save(confirmation())

        self.db.add_all.assert_not_called()

    def test_commit_failure_rolls_back(self):
        self.db.commit.side_effect = SQLAlchemyError("private database detail")

        with self.assertRaises(SQLAlchemyError):
            self.save(confirmation())

        self.db.rollback.assert_called_once()

    def test_explicit_confirmation_is_required_and_fields_are_validated(self):
        with self.assertRaises(ValidationError):
            MedicineConfirmationInput(
                candidate_index=0,
                line_number=1,
                confirmed=False,
                medicine_name="Name",
            )
        with self.assertRaises(ValidationError):
            MedicineConfirmationInput(
                candidate_index=0,
                line_number=1,
                confirmed=True,
                medicine_name="   ",
            )
        with self.assertRaises(ValidationError):
            MedicineConfirmationInput(
                candidate_index=0,
                line_number=0,
                confirmed=True,
                medicine_name="Name",
            )
        with self.assertRaises(ValidationError):
            MedicineConfirmationRequest(
                confirmations=[confirmation(line_number=1), confirmation(candidate_index=1, line_number=1)]
            )

    def test_line_number_accepts_values_above_1000_and_rejects_invalid_values(self):
        accepted = MedicineConfirmationInput(
            candidate_index=0,
            line_number=1001,
            confirmed=True,
            medicine_name="Name",
        )
        self.assertEqual(accepted.line_number, 1001)

        for invalid_line_number in (0, -1, 1001.5, "1001"):
            with self.subTest(line_number=invalid_line_number):
                with self.assertRaises(ValidationError):
                    MedicineConfirmationInput(
                        candidate_index=0,
                        line_number=invalid_line_number,
                        confirmed=True,
                        medicine_name="Name",
                    )


if __name__ == "__main__":
    unittest.main()
