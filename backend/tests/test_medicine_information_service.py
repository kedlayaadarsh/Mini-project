from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, patch
from uuid import uuid4

import httpx

from app.models import Medicine, MedicineInformation
from app.services.medicine_information_service import (
    MedicineInformationCatalogueEntryNotFoundError,
    MedicineInformationPrescriptionNotFoundError,
    get_medicine_information,
)


class MedicineInformationServiceTests(TestCase):
    def setUp(self):
        self.owner_id = uuid4()
        self.prescription_id = uuid4()
        self.medicine = Medicine(
            id=uuid4(), canonical_name="Synthetic example name", brand_name="Example brand",
            dosage_form="tablet", route="oral",
        )
        self.medicine.aliases = []
        self.medicine.information = None
        self.db = MagicMock()
        self.db.scalar.return_value = self.medicine
        self.owned_prescription = patch(
            "app.services.medicine_information_service.get_prescription",
            return_value=SimpleNamespace(id=self.prescription_id),
        )
        self.owned_prescription.start()
        self.addCleanup(self.owned_prescription.stop)

    def test_catalogue_medicine_without_source_is_not_presented_as_medical_fact(self):
        with patch("app.services.medicine_information_service._dailymed_information", return_value={"status": "not_found"}):
            result = get_medicine_information(self.db, self.owner_id, self.prescription_id, self.medicine.id)

        self.assertEqual(result["status"], "not_found")
        self.assertEqual(result["generic_name"], "Synthetic example name")
        self.assertEqual(result["brand_names"], ["Example brand"])
        self.assertIsNone(result["uses"])
        self.assertIsNone(result["source_reference"])

    def test_daily_med_label_sections_include_identifiable_source(self):
        search = MagicMock()
        search.json.return_value = {"data": [{"setid": "synthetic-set-id", "title": "Synthetic example name label", "published_date": "2026-01-02"}]}
        search.raise_for_status.return_value = None
        label_xml = b'''<document xmlns="urn:test"><section><code code="34067-9"/><text>Use section.</text></section><section><code code="34084-4"/><text>Side effect section.</text></section></document>'''
        label = MagicMock(content=label_xml)
        label.raise_for_status.return_value = None
        with patch("app.services.medicine_information_service.httpx.get", side_effect=[search, label]) as get:
            result = get_medicine_information(self.db, self.owner_id, self.prescription_id, self.medicine.id)

        self.assertEqual(result["status"], "found")
        self.assertEqual(result["uses"], "Use section.")
        self.assertEqual(result["side_effects"], "Side effect section.")
        self.assertEqual(result["source_name"], "DailyMed (U.S. National Library of Medicine)")
        self.assertIn("synthetic-set-id", result["source_reference"])
        self.assertEqual(get.call_count, 2)

    def test_external_source_failure_is_returned_as_unavailable(self):
        with patch("app.services.medicine_information_service.httpx.get", side_effect=httpx.TimeoutException("timeout")):
            result = get_medicine_information(self.db, self.owner_id, self.prescription_id, self.medicine.id)

        self.assertEqual(result["status"], "unavailable")
        self.assertIsNone(result.get("uses"))

    def test_untrusted_local_source_is_not_returned(self):
        self.medicine.information = MedicineInformation(
            id=uuid4(), medicine_id=self.medicine.id, uses="Untrusted text",
            source_name="Claimed source", source_reference="https://dailymed.nlm.nih.gov.example.invalid/forged",
            side_effects=None, precautions=None, contraindications=None,
        )
        with patch("app.services.medicine_information_service._dailymed_information", return_value={"status": "not_found"}):
            result = get_medicine_information(self.db, self.owner_id, self.prescription_id, self.medicine.id)

        self.assertEqual(result["status"], "not_found")
        self.assertIsNone(result["uses"])

    def test_ownership_is_checked_before_catalogue_or_external_lookup(self):
        with patch("app.services.medicine_information_service.get_prescription", return_value=None), patch(
            "app.services.medicine_information_service.httpx.get"
        ) as http_get:
            with self.assertRaises(MedicineInformationPrescriptionNotFoundError):
                get_medicine_information(self.db, self.owner_id, self.prescription_id, self.medicine.id)
        self.db.scalar.assert_not_called()
        http_get.assert_not_called()

    def test_missing_catalogue_entry_is_a_safe_not_found(self):
        self.db.scalar.return_value = None
        with self.assertRaises(MedicineInformationCatalogueEntryNotFoundError):
            get_medicine_information(self.db, self.owner_id, self.prescription_id, uuid4())

