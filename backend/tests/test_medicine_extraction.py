from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
from uuid import uuid4

import unittest

from app.ai_engine.medicine_extraction import extract_medicine_candidates
from app.models import Medicine, MedicineAlias, Prescription, User
from app.schemas.medicine_extraction import MedicineExtractionCandidate
from app.services.medicine_extraction_service import (
    MedicineExtractionNotFoundError,
    extract_prescription_medicines,
)


class MedicineExtractionRuleTests(unittest.TestCase):
    def test_extracts_name_strength_dosage_frequency_duration_route_and_instructions(self):
        candidate = extract_medicine_candidates(
            "Amoxicillin 500 mg - 1 capsule PO TID for 7 days after food"
        )[0]

        self.assertEqual(candidate.medicine_name, "Amoxicillin")
        self.assertEqual(candidate.line_number, 1)
        self.assertEqual(candidate.strength, "500 mg")
        self.assertEqual(candidate.dosage_form, "capsule")
        self.assertEqual(candidate.dosage, "1 capsule")
        self.assertEqual(candidate.frequency, "TID")
        self.assertEqual(candidate.duration, "for 7 days")
        self.assertEqual(candidate.route, "PO")
        self.assertEqual(candidate.additional_instructions, "after food")
        self.assertEqual(candidate.uncertain_fields, ())
        self.assertFalse(candidate.review_required)

    def test_missing_or_unclear_fields_remain_null_and_uncertain(self):
        candidate = extract_medicine_candidates("UnclearName 500 mg")[0]

        self.assertEqual(candidate.medicine_name, "UnclearName")
        self.assertEqual(candidate.strength, "500 mg")
        self.assertIsNone(candidate.dosage)
        self.assertIsNone(candidate.frequency)
        self.assertIn("dosage", candidate.uncertain_fields)
        self.assertIn("route", candidate.uncertain_fields)

    def test_ambiguous_frequency_abbreviation_is_flagged(self):
        candidate = extract_medicine_candidates("ExampleMed 10 mg 1 tablet OD")[0]

        self.assertEqual(candidate.frequency, "OD")
        self.assertIn("frequency", candidate.uncertain_fields)

    def test_multiple_medicine_lines_produce_separate_candidates(self):
        candidates = extract_medicine_candidates(
            "- Amoxicillin 500 mg 1 capsule TID x 7 days\n"
            "2. Metformin 500 mg 1 tablet BD for 14 days"
        )

        self.assertEqual(len(candidates), 2)
        self.assertEqual([candidate.medicine_name for candidate in candidates], ["Amoxicillin", "Metformin"])
        self.assertEqual([candidate.line_number for candidate in candidates], [1, 2])

    def test_source_lines_survive_filtering_and_repeated_medicine_names(self):
        candidates = extract_medicine_candidates(
            "PRESCRIPTION\n"
            "Drink plenty of water\n"
            "Aspirin 81 mg daily\n"
            "Follow up after one week\n"
            "Aspirin 100 mg daily"
        )

        self.assertEqual([candidate.medicine_name for candidate in candidates], ["Aspirin", "Aspirin"])
        self.assertEqual([candidate.line_number for candidate in candidates], [3, 5])

    def test_candidate_schema_requires_a_positive_source_line_number(self):
        payload = {
            "line_number": 0,
            "source_text": "Aspirin 81 mg",
            "medicine_name": "Aspirin",
            "strength": "81 mg",
            "dosage": None,
            "frequency": None,
            "duration": None,
            "route": None,
            "additional_instructions": None,
            "uncertain_fields": [],
            "medicine_match": {"status": "unmatched", "candidates": [], "confirmed": False},
        }
        with self.assertRaises(ValueError):
            MedicineExtractionCandidate.model_validate(payload)

    def test_hospital_doctor_address_date_and_heading_lines_are_ignored(self):
        candidates = extract_medicine_candidates(
            "City General Hospital\n"
            "Dr Ada Lovelace\n"
            "Jane Doe, MD\n"
            "123 Oak Street, Springfield\n"
            "2025-03-04\n"
            "March 4, 2025\n"
            "PRESCRIPTION\n"
            "Medicines:\n"
            "Rx:\n"
            "• Central Clinic\n"
            "• Dr Morgan Ellis"
        )

        self.assertEqual(candidates, [])

    def test_legitimate_medicine_only_lines_need_exact_catalogue_evidence(self):
        candidates = extract_medicine_candidates(
            "Amoxicillin\n• Metformin\n- UnlistedName",
            known_medicine_names=["Amoxicillin", "Metformin"],
        )

        self.assertEqual([candidate.medicine_name for candidate in candidates], ["Amoxicillin", "Metformin"])
        self.assertTrue(all("medicine_name" in candidate.uncertain_fields for candidate in candidates))

    def test_non_medicine_bullet_instructions_are_ignored(self):
        candidates = extract_medicine_candidates(
            "- Drink plenty of water\n"
            "• Follow up after one week\n"
            "1. Continue normal activities\n"
            "2) Contact your doctor\n"
            "* Avoid strenuous activity"
        )

        self.assertEqual(candidates, [])

    def test_bullet_medicines_with_details_or_catalogue_match_are_retained(self):
        candidates = extract_medicine_candidates(
            "- Amoxicillin 500 mg 1 capsule TID\n"
            "• Metformin",
            known_medicine_names=["Metformin"],
        )

        self.assertEqual([candidate.medicine_name for candidate in candidates], ["Amoxicillin", "Metformin"])

    def test_two_medicines_on_one_line_are_flagged_without_combining_fields(self):
        candidate = extract_medicine_candidates(
            "Amoxicillin 500 mg and Metformin 500 mg"
        )[0]

        self.assertEqual(candidate.candidate_status, "ambiguous")
        self.assertTrue(candidate.review_required)
        self.assertIsNone(candidate.medicine_name)
        self.assertIsNone(candidate.strength)
        self.assertEqual(candidate.source_text, "Amoxicillin 500 mg and Metformin 500 mg")

    def test_two_known_medicines_on_one_line_are_flagged_with_only_one_strength(self):
        candidate = extract_medicine_candidates(
            "Amoxicillin 500 mg and Metformin",
            known_medicine_names=["Amoxicillin", "Metformin"],
        )[0]

        self.assertEqual(candidate.candidate_status, "ambiguous")
        self.assertTrue(candidate.review_required)
        self.assertIsNone(candidate.medicine_name)
        self.assertIsNone(candidate.strength)

    def test_and_in_an_ordinary_instruction_does_not_make_multiple_medicines(self):
        candidates = extract_medicine_candidates(
            "Aspirin 81 mg; take with food and drink water",
            known_medicine_names=["Aspirin"],
        )

        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].candidate_status, "extracted")
        self.assertNotEqual(candidates[0].candidate_status, "ambiguous")

    def test_extraction_does_not_report_an_accuracy_confidence(self):
        candidate = extract_medicine_candidates("Aspirin 81 mg")[0]

        self.assertFalse(hasattr(candidate, "confidence"))


class MedicineExtractionServiceTests(unittest.TestCase):
    def setUp(self):
        self.db = MagicMock()
        self.owner_id = uuid4()
        self.prescription_id = uuid4()
        self.profile_id = uuid4()
        now = datetime.now(timezone.utc)
        self.prescription = Prescription(
            id=self.prescription_id,
            patient_profile_id=self.profile_id,
            ocr_result={"text": "Amoxycillin 500 mg 1 capsule TID for 7 days"},
            verification_status="pending",
            created_at=now,
            updated_at=now,
        )
        self.medicine = Medicine(id=uuid4(), canonical_name="Amoxicillin")
        self.alias = MedicineAlias(
            id=uuid4(),
            medicine_id=self.medicine.id,
            alias_text="Amoxycillin",
            normalized_alias="amoxycillin",
            locale="en",
        )
        self.db.scalars.side_effect = [MagicMock(all=MagicMock(return_value=[self.medicine])), MagicMock(all=MagicMock(return_value=[self.alias]))]
        self.lookup = patch(
            "app.services.medicine_extraction_service.get_prescription",
            return_value=self.prescription,
        )
        self.lookup.start()

    def tearDown(self):
        self.lookup.stop()

    def test_fuzzy_candidate_matching_uses_catalogue_and_never_confirms(self):
        result = extract_prescription_medicines(self.db, self.owner_id, self.prescription_id)

        match = result["candidates"][0]["medicine_match"]
        self.assertEqual(match["status"], "candidate")
        self.assertEqual(match["candidates"][0]["medicine_id"], self.medicine.id)
        self.assertFalse(match["confirmed"])
        self.assertFalse(result["verified"])
        self.assertFalse(result["candidates"][0]["verified"])
        self.assertEqual(result["candidates"][0]["line_number"], 1)

    def test_service_keeps_original_line_numbers_after_filtering(self):
        self.prescription.ocr_result = {"text": "PRESCRIPTION\nAspirin 81 mg\nDrink plenty of water\nAspirin 100 mg"}

        result = extract_prescription_medicines(self.db, self.owner_id, self.prescription_id)

        self.assertEqual([candidate["line_number"] for candidate in result["candidates"]], [2, 4])

    def test_unmatched_name_is_not_guessed(self):
        self.prescription.ocr_result = {"text": "Quorblax 999 mg"}

        result = extract_prescription_medicines(self.db, self.owner_id, self.prescription_id)

        self.assertEqual(result["candidates"][0]["medicine_match"]["status"], "unmatched")
        self.assertEqual(result["candidates"][0]["medicine_match"]["candidates"], [])

    def test_close_catalogue_matches_are_returned_as_ambiguous(self):
        second_medicine = Medicine(id=uuid4(), canonical_name="Amoxicillin")
        self.prescription.ocr_result = {"text": "Amoxicillin 500 mg"}
        self.db.scalars.side_effect = [
            MagicMock(all=MagicMock(return_value=[self.medicine, second_medicine])),
            MagicMock(all=MagicMock(return_value=[])),
        ]

        result = extract_prescription_medicines(self.db, self.owner_id, self.prescription_id)

        self.assertEqual(result["candidates"][0]["medicine_match"]["status"], "ambiguous")
        self.assertEqual(len(result["candidates"][0]["medicine_match"]["candidates"]), 2)

    def test_known_catalogue_name_without_dosage_is_retained(self):
        self.prescription.ocr_result = {"text": "Amoxicillin"}

        result = extract_prescription_medicines(self.db, self.owner_id, self.prescription_id)

        self.assertEqual(len(result["candidates"]), 1)
        self.assertEqual(result["candidates"][0]["medicine_name"], "Amoxicillin")
        self.assertIn("medicine_name", result["candidates"][0]["uncertain_fields"])

    def test_ambiguous_single_line_returns_needs_review_without_merging(self):
        self.prescription.ocr_result = {"text": "Amoxicillin 500 mg and Metformin 500 mg"}

        result = extract_prescription_medicines(self.db, self.owner_id, self.prescription_id)

        self.assertEqual(result["extraction_status"], "needs_review")
        self.assertEqual(len(result["candidates"]), 1)
        self.assertEqual(result["candidates"][0]["candidate_status"], "ambiguous")
        self.assertIsNone(result["candidates"][0]["medicine_name"])
        self.assertFalse(result["candidates"][0]["verified"])

    def test_missing_extracted_fields_set_overall_status_to_needs_review(self):
        self.prescription.ocr_result = {"text": "Amoxicillin 500 mg"}

        result = extract_prescription_medicines(self.db, self.owner_id, self.prescription_id)

        self.assertTrue(result["candidates"][0]["review_required"])
        self.assertEqual(result["extraction_status"], "needs_review")

    def test_original_ocr_and_verification_fields_are_preserved(self):
        original = dict(self.prescription.ocr_result)

        extract_prescription_medicines(self.db, self.owner_id, self.prescription_id)

        self.assertEqual(self.prescription.ocr_result, original)
        self.assertEqual(self.prescription.verification_status, "pending")
        self.assertIsNone(self.prescription.verified_at)
        self.db.add.assert_not_called()
        self.db.commit.assert_not_called()

    def test_owned_prescription_is_required(self):
        with patch("app.services.medicine_extraction_service.get_prescription", return_value=None):
            with self.assertRaises(MedicineExtractionNotFoundError):
                extract_prescription_medicines(self.db, self.owner_id, self.prescription_id)


if __name__ == "__main__":
    unittest.main()
