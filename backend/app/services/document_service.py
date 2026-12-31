"""Private, owner-scoped healthcare document storage and metadata operations."""

from __future__ import annotations

import logging
import re
import uuid
from pathlib import Path

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import Appointment, HealthcareDocument, PatientProfile
from app.schemas.document import HealthcareDocumentUpdate
from app.services.prescription_service import (
    DEFAULT_STORAGE_DIR,
    InvalidUploadError,
    UploadTooLargeError,
    _cleanup_file,
    _safe_original_filename,
    _validated_file,
    _write_private_file,
    MAX_UPLOAD_SIZE_BYTES,
    open_document_descriptor,
)

logger = logging.getLogger(__name__)


class DocumentNotFoundError(Exception):
    """Document is absent or not owned by the authenticated user."""


class DocumentProfileNotFoundError(Exception):
    """Patient profile is absent or not owned by the authenticated user."""


class DocumentAppointmentNotFoundError(Exception):
    """Appointment is absent or not owned by the authenticated user."""


def _owned_document_query(owner_id: uuid.UUID, document_id: uuid.UUID):
    return (
        select(HealthcareDocument)
        .join(PatientProfile, PatientProfile.id == HealthcareDocument.patient_profile_id)
        .where(HealthcareDocument.id == document_id, PatientProfile.owner_user_id == owner_id)
    )


def get_document(db: Session, owner_id: uuid.UUID, document_id: uuid.UUID) -> HealthcareDocument | None:
    return db.scalar(_owned_document_query(owner_id, document_id))


def list_documents(
    db: Session,
    owner_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
    query: str | None = None,
    document_type: str | None = None,
    date_from=None,
    date_to=None,
) -> list[HealthcareDocument]:
    statement = (
        select(HealthcareDocument)
        .join(PatientProfile, PatientProfile.id == HealthcareDocument.patient_profile_id)
        .where(PatientProfile.owner_user_id == owner_id)
    )
    if query and query.strip():
        pattern = f"%{query.strip()}%"
        statement = statement.where(or_(HealthcareDocument.title.ilike(pattern), HealthcareDocument.original_filename.ilike(pattern), HealthcareDocument.facility_name.ilike(pattern)))
    if document_type:
        statement = statement.where(HealthcareDocument.document_type == document_type)
    if date_from:
        statement = statement.where(HealthcareDocument.visit_date >= date_from)
    if date_to:
        statement = statement.where(HealthcareDocument.visit_date <= date_to)
    return list(db.scalars(statement.order_by(HealthcareDocument.created_at.desc()).limit(limit).offset(offset)).all())


def create_document(
    db: Session,
    owner_id: uuid.UUID,
    profile_id: uuid.UUID,
    filename: str,
    content: bytes,
    *,
    document_type: str,
    title: str | None = None,
    facility_name: str | None = None,
    visit_date=None,
    appointment_id: uuid.UUID | None = None,
    storage_dir: Path | None = None,
) -> HealthcareDocument:
    if not content:
        raise InvalidUploadError("Uploaded file is empty")
    if len(content) > MAX_UPLOAD_SIZE_BYTES:
        raise UploadTooLargeError("Uploaded file exceeds the size limit")
    media_type, extension = _validated_file(filename, content)
    profile = db.scalar(select(PatientProfile.id).where(PatientProfile.id == profile_id, PatientProfile.owner_user_id == owner_id))
    if profile is None:
        raise DocumentProfileNotFoundError("Patient profile not found")
    if appointment_id is not None:
        appointment = db.scalar(select(Appointment.id).where(Appointment.id == appointment_id, Appointment.user_id == owner_id))
        if appointment is None:
            raise DocumentAppointmentNotFoundError("Appointment not found")
    storage_key, stored_path = _write_private_file(storage_dir or DEFAULT_STORAGE_DIR, extension, content)
    document = HealthcareDocument(
        id=uuid.uuid4(), patient_profile_id=profile_id, uploaded_by_user_id=owner_id,
        document_type=document_type, title=title.strip() if title else None,
        facility_name=facility_name.strip() if facility_name else None, visit_date=visit_date,
        appointment_id=appointment_id, storage_key=storage_key,
        original_filename=_safe_original_filename(filename), media_type=media_type,
        byte_size=len(content),
    )
    try:
        db.add(document)
        db.commit()
        db.refresh(document)
    except Exception:
        try:
            db.rollback()
        except Exception:
            logger.warning("Healthcare document transaction rollback failed")
        _cleanup_file(stored_path, reason="database persistence")
        raise
    return document


def update_document(db: Session, owner_id: uuid.UUID, document_id: uuid.UUID, payload: HealthcareDocumentUpdate) -> HealthcareDocument:
    document = get_document(db, owner_id, document_id)
    if document is None:
        raise DocumentNotFoundError("Document not found")
    changes = payload.model_dump(exclude_unset=True)
    if "appointment_id" in changes and changes["appointment_id"] is not None:
        appointment = db.scalar(select(Appointment.id).where(Appointment.id == changes["appointment_id"], Appointment.user_id == owner_id))
        if appointment is None:
            raise DocumentAppointmentNotFoundError("Appointment not found")
    for field, value in changes.items():
        setattr(document, field, value)
    try:
        db.commit()
        db.refresh(document)
    except Exception:
        db.rollback()
        raise
    return document


def delete_document(db: Session, owner_id: uuid.UUID, document_id: uuid.UUID, *, storage_dir: Path | None = None) -> None:
    document = get_document(db, owner_id, document_id)
    if document is None:
        raise DocumentNotFoundError("Document not found")
    key = document.storage_key
    if re.fullmatch(r"[0-9a-f]{32}\.(?:pdf|png|jpg|gif|webp)", key) is None:
        raise DocumentNotFoundError("Document not found")
    try:
        db.delete(document)
        db.commit()
    except Exception:
        db.rollback()
        raise
    path = (storage_dir or DEFAULT_STORAGE_DIR) / key
    try:
        path.unlink(missing_ok=True)
    except OSError as exc:
        logger.warning("Could not remove private healthcare document after metadata deletion (errno=%s)", exc.errno)


def open_owned_document(db: Session, owner_id: uuid.UUID, document_id: uuid.UUID):
    document = get_document(db, owner_id, document_id)
    if document is None:
        return None, None
    return document, open_document_descriptor(document)
