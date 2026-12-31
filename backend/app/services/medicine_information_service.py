"""Ownership-scoped lookup of catalogue information and DailyMed label text."""

from __future__ import annotations

import re
from urllib.parse import quote
from urllib.parse import urlparse
from uuid import UUID
from xml.etree import ElementTree

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Medicine
from app.services.prescription_service import get_prescription

DAILYMED_BASE_URL = "https://dailymed.nlm.nih.gov/dailymed/services/v2"
DAILYMED_LABEL_PAGE = "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid={}"
REQUEST_TIMEOUT_SECONDS = 2.5
MAX_SECTION_TEXT_LENGTH = 1800
SECTION_CODES = {
    "uses": "34067-9",
    "contraindications": "34070-3",
    "precautions": "43685-7",
    "side_effects": "34084-4",
    "interactions": "34073-7",
    "mechanism": "43679-0",
}


class MedicineInformationPrescriptionNotFoundError(Exception):
    """The prescription does not exist or is not owned by the current user."""


class MedicineInformationCatalogueEntryNotFoundError(Exception):
    """The selected medicine ID does not exist in the catalogue."""


def _trusted_local_information(information) -> bool:
    if not information or not information.source_name or not information.source_reference:
        return False
    parsed = urlparse(information.source_reference)
    host = (parsed.hostname or "").casefold().rstrip(".")
    trusted_hosts = ("dailymed.nlm.nih.gov", "medlineplus.gov", "nhs.uk", "fda.gov")
    return parsed.scheme == "https" and any(host == domain or host.endswith("." + domain) for domain in trusted_hosts)


def _label_section_text(root: ElementTree.Element, code: str) -> str | None:
    for section in root.iter():
        if section.tag.rsplit("}", 1)[-1] != "section":
            continue
        section_code = next(
            (node for node in section if node.tag.rsplit("}", 1)[-1] == "code"),
            None,
        )
        if section_code is None or section_code.attrib.get("code") != code:
            continue
        text_node = next(
            (node for node in section if node.tag.rsplit("}", 1)[-1] == "text"),
            section,
        )
        text = " ".join(" ".join(text_node.itertext()).split())
        if text:
            return text[:MAX_SECTION_TEXT_LENGTH]
    return None


def _matches_catalogue_name(title: str, names: list[str]) -> bool:
    normalized_title = re.sub(r"[^a-z0-9]+", " ", title.casefold()).strip()
    for name in names:
        normalized_name = re.sub(r"[^a-z0-9]+", " ", name.casefold()).strip()
        if normalized_name and re.search(
            r"(?<![a-z0-9])" + re.escape(normalized_name) + r"(?![a-z0-9])",
            normalized_title,
        ):
            return True
    return False


def _dailymed_information(medicine: Medicine) -> dict:
    """Fetch exact-name-matched, public FDA/NLM label sections with a timeout."""
    names = [medicine.canonical_name]
    if medicine.brand_name:
        names.append(medicine.brand_name)
    try:
        response = httpx.get(
            f"{DAILYMED_BASE_URL}/spls.json",
            params={"drug_name": medicine.canonical_name, "name_type": "both", "pagesize": 10, "page": 1},
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        data = response.json().get("data", [])
        label = next(
            (
                item for item in data
                if isinstance(item, dict)
                and isinstance(item.get("setid"), str)
                and isinstance(item.get("title"), str)
                and _matches_catalogue_name(item["title"], names)
            ),
            None,
        )
        if label is None:
            return {"status": "not_found"}
        set_id = label["setid"]
        label_response = httpx.get(
            f"{DAILYMED_BASE_URL}/spls/{quote(set_id, safe='')}.xml",
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        label_response.raise_for_status()
        root = ElementTree.fromstring(label_response.content)
        extracted = {field: _label_section_text(root, code) for field, code in SECTION_CODES.items()}
        if not any(extracted.values()):
            return {"status": "not_found"}
        return {
            "status": "found",
            **extracted,
            "source_name": "DailyMed (U.S. National Library of Medicine)",
            "source_reference": DAILYMED_LABEL_PAGE.format(quote(set_id, safe="")),
            "source_published_date": label.get("published_date"),
        }
    except (httpx.HTTPError, ValueError, ElementTree.ParseError, AttributeError, TypeError):
        return {"status": "unavailable"}


def get_medicine_information(
    db: Session,
    owner_user_id: UUID,
    prescription_id: UUID,
    medicine_id: UUID,
) -> dict:
    """Return sourced general info only after checking prescription ownership."""
    prescription = get_prescription(db, owner_user_id, prescription_id)
    if prescription is None:
        raise MedicineInformationPrescriptionNotFoundError("Prescription not found")

    medicine = db.scalar(
        select(Medicine)
        .options(selectinload(Medicine.information), selectinload(Medicine.aliases))
        .where(Medicine.id == medicine_id)
    )
    if medicine is None:
        raise MedicineInformationCatalogueEntryNotFoundError("Medicine catalogue entry not found")

    result = {
        "medicine_id": medicine.id,
        "generic_name": medicine.canonical_name,
        "brand_names": [medicine.brand_name] if medicine.brand_name else [],
        "dosage_form": medicine.dosage_form,
        "route": medicine.route,
        "category": None,
        "uses": None,
        "mechanism": None,
        "side_effects": None,
        "precautions": None,
        "contraindications": None,
        "interactions": None,
        "source_name": None,
        "source_reference": None,
        "source_published_date": None,
    }

    information = medicine.information
    if _trusted_local_information(information):
        result.update(
            status="found",
            uses=information.uses,
            side_effects=information.side_effects,
            precautions=information.precautions,
            contraindications=information.contraindications,
            source_name=information.source_name,
            source_reference=information.source_reference,
        )
        return result

    result.update(_dailymed_information(medicine))
    return result
