"""Conservative, source-preserving medicine candidate extraction.

This module identifies text that resembles medicine instructions. It does not
interpret an instruction as verified or recommend a dose.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


_STRENGTH_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:mcg|µg|mg|g|kg|ml|mL|L|%|IU|units?)"
    r"(?:\s*/\s*\d+(?:\.\d+)?\s*(?:mcg|µg|mg|g|ml|mL|L))?\b",
    re.IGNORECASE,
)
_DOSAGE_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:tablets?|tabs?|capsules?|caps?|puffs?|drops?| sachets?|"
    r" mL|ml|teaspoons?|tsp|patch(?:es)?|sprays?|suppositories?)\b",
    re.IGNORECASE,
)
_DOSAGE_FORM_RE = re.compile(
    r"\b(?:tablets?|tabs?|capsules?|caps?|syrups?|suspensions?|solutions?|drops?|"
    r"creams?|ointments?|gels?|injections?|patches?|inhalers?|sprays?|suppositories?|"
    r"powders?|sachets?)\b",
    re.IGNORECASE,
)
_FREQUENCY_RE = re.compile(
    r"\b(?:once|twice|three times|four times)\s+(?:a|per)\s+day\b|"
    r"\b(?:daily|once daily|every day)\b|"
    r"\b(?:every\s+\d+\s*(?:hours?|hrs?|days?)|q\s*\d+\s*h)\b|"
    r"\b(?:OD|QD|BD|BID|TDS|TID|QID|QHS|PRN|SOS)\b",
    re.IGNORECASE,
)
_DURATION_RE = re.compile(
    r"\b(?:for\s+)?\d+(?:\.\d+)?\s*(?:days?|weeks?|months?)\b|"
    r"\b(?:x|×)\s*\d+\s*(?:d|days?|w|weeks?)\b",
    re.IGNORECASE,
)
_ROUTE_RE = re.compile(
    r"\b(?:oral|by mouth|PO|topical|cutaneous|IV|intravenous|IM|intramuscular|"
    r"SC|subcutaneous|SL|sublingual|inhaled|inhalation|rectal|ophthalmic|otic|nasal)\b",
    re.IGNORECASE,
)
_INSTRUCTION_RE = re.compile(
    r"\b(?:after food|with food|before food|before meals?|after meals?|with meals?|"
    r"at bedtime|as needed|shake well|do not crush|take with water)\b",
    re.IGNORECASE,
)
_LEADING_MARKER_RE = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s*")
_INSTRUCTION_ONLY_RE = re.compile(r"^(?:take|use|apply|administer|give)\b", re.IGNORECASE)
_NON_MEDICINE_INSTRUCTION_RE = re.compile(
    r"^\s*(?:drink\s+plenty\s+of\s+water|follow\s+up\s+after\s+"
    r"(?:one|two|three|\d+)\s+weeks?|continue\s+normal\s+activities|"
    r"contact\s+your\s+doctor|avoid\s+strenuous\s+activity)\b",
    re.IGNORECASE,
)
_DATE_ONLY_RE = re.compile(
    r"^\s*(?:\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}|"
    r"\d{1,2}\s+[A-Za-z]{3,9}\s+\d{2,4}|"
    r"[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{2,4})\s*$"
)
_METADATA_RE = re.compile(
    r"^\s*(?:address\b|phone\b|tel\b|date\b|patient\b|age\b|diagnosis\b|"
    r"prescription\b|medications?\b|medicines?\b|rx\b|signature\b)",
    re.IGNORECASE,
)
_PERSON_OR_FACILITY_RE = re.compile(
    r"\b(?:hospital|clinic|medical\s+centre|medical\s+center)\b|"
    r"(?:^|[,;])\s*(?:dr\.?|doctor\b|physician\b|prescriber\b|consultant\b)|"
    r",?\s+(?:MD|DO|MBBS|FRCS)\b",
    re.IGNORECASE,
)
_ADDRESS_RE = re.compile(r"\b(?:street|st\.?|road|rd\.?|avenue|ave\.?|lane|ln\.?|"
                         r"boulevard|blvd\.?|postal\s+code|zip\s+code|p\.o\.\s+box)\b", re.IGNORECASE)


@dataclass(frozen=True)
class ExtractedMedicineCandidate:
    """One unverified candidate with source evidence and review state."""

    line_number: int
    source_text: str
    medicine_name: str | None
    strength: str | None
    dosage_form: str | None
    dosage: str | None
    frequency: str | None
    duration: str | None
    route: str | None
    additional_instructions: str | None
    uncertain_fields: tuple[str, ...]
    candidate_status: str
    review_required: bool


def _first(pattern: re.Pattern[str], text: str) -> str | None:
    match = pattern.search(text)
    return match.group(0).strip() if match else None


def _remove_matches(text: str, patterns: tuple[re.Pattern[str], ...]) -> str:
    for pattern in patterns:
        text = pattern.sub(" ", text)
    return re.sub(r"[\s,;:|()[\]{}]+", " ", text).strip(" .-–—")


def _known_name_occurrences(text: str, known_names: tuple[str, ...]) -> list[tuple[int, int, str]]:
    occurrences: list[tuple[int, int, str]] = []
    for known_name in known_names:
        if not known_name.strip():
            continue
        pattern = re.compile(r"(?<!\w)" + re.escape(known_name.strip()) + r"(?!\w)", re.IGNORECASE)
        for match in pattern.finditer(text):
            occurrences.append((match.start(), match.end(), known_name.strip()))
    occurrences.sort(key=lambda item: (item[0], -(item[1] - item[0])))
    distinct: list[tuple[int, int, str]] = []
    for occurrence in occurrences:
        if distinct and occurrence[0] < distinct[-1][1]:
            continue
        distinct.append(occurrence)
    return distinct


def _ambiguous_line(source_text: str, line_number: int) -> ExtractedMedicineCandidate:
    return ExtractedMedicineCandidate(
        line_number=line_number,
        source_text=source_text,
        medicine_name=None,
        strength=None,
        dosage_form=None,
        dosage=None,
        frequency=None,
        duration=None,
        route=None,
        additional_instructions=None,
        uncertain_fields=("medicine_name", "strength", "dosage", "frequency", "duration", "route"),
        candidate_status="ambiguous",
        review_required=True,
    )


def _parse_line(line: str, line_number: int, known_names: tuple[str, ...]) -> ExtractedMedicineCandidate | None:
    source_text = _LEADING_MARKER_RE.sub("", line).strip()
    if not source_text:
        return None
    if _NON_MEDICINE_INSTRUCTION_RE.match(source_text):
        return None
    if (
        _DATE_ONLY_RE.fullmatch(source_text)
        or _METADATA_RE.match(source_text)
        or _PERSON_OR_FACILITY_RE.search(source_text)
        or _ADDRESS_RE.search(source_text)
    ):
        return None

    strength = _first(_STRENGTH_RE, source_text)
    dosage_form = _first(_DOSAGE_FORM_RE, source_text)
    dosage = _first(_DOSAGE_RE, source_text)
    frequency = _first(_FREQUENCY_RE, source_text)
    duration = _first(_DURATION_RE, source_text)
    route = _first(_ROUTE_RE, source_text)
    instruction = _first(_INSTRUCTION_RE, source_text)
    known_occurrences = _known_name_occurrences(source_text, known_names)
    if len(known_occurrences) > 1 or len(list(_STRENGTH_RE.finditer(source_text))) > 1:
        return _ambiguous_line(source_text, line_number)

    name = _remove_matches(
        source_text,
        (_STRENGTH_RE, _DOSAGE_RE, _FREQUENCY_RE, _DURATION_RE, _ROUTE_RE, _INSTRUCTION_RE),
    )
    if not name or _INSTRUCTION_ONLY_RE.match(name):
        name = None

    has_prescription_detail = any((strength, dosage, frequency, duration, route))
    exact_catalogue_name = len(known_occurrences) == 1 and source_text.casefold().strip() == known_occurrences[0][2].casefold()
    if not (has_prescription_detail or exact_catalogue_name):
        return None
    if not name and not has_prescription_detail:
        return None

    uncertain: list[str] = []
    for field, value in (
        ("medicine_name", name),
        ("strength", strength),
        ("dosage", dosage),
        ("frequency", frequency),
        ("duration", duration),
        ("route", route),
    ):
        if value is None:
            uncertain.append(field)
    # OD has more than one common meaning on prescriptions, so retain the
    # observed abbreviation but flag it for user review.
    if frequency and frequency.casefold() == "od":
        uncertain.append("frequency")
    if name and not any((strength, dosage, frequency, duration, route)):
        uncertain.append("medicine_name")
    return ExtractedMedicineCandidate(
        line_number=line_number,
        source_text=source_text,
        medicine_name=name,
        strength=strength,
        dosage_form=dosage_form,
        dosage=dosage,
        frequency=frequency,
        duration=duration,
        route=route,
        additional_instructions=instruction,
        uncertain_fields=tuple(uncertain),
        candidate_status="extracted",
        review_required=bool(uncertain),
    )


def extract_medicine_candidates(
    ocr_text: str,
    *,
    known_medicine_names: tuple[str, ...] | list[str] = (),
) -> list[ExtractedMedicineCandidate]:
    """Extract supported candidate lines and flag unsplittable multi-entry lines.

    Lines without prescription details are retained only when they exactly
    match a supplied catalogue name. A list marker alone is never evidence.
    No accuracy probability is computed.
    """
    if not isinstance(ocr_text, str):
        return []
    candidates = []
    for line_number, line in enumerate(ocr_text.splitlines(), start=1):
        parsed = _parse_line(line, line_number, tuple(known_medicine_names))
        if parsed is not None:
            candidates.append(parsed)
    return candidates
