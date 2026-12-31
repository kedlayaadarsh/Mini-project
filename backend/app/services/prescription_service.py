"""Private prescription file storage and database persistence."""

from __future__ import annotations

import hashlib
import logging
import os
import re
import stat
import uuid
import warnings
from io import BytesIO
from pathlib import Path
from typing import Final

from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader
from sqlalchemy import and_, select
from sqlalchemy.orm import Session, selectinload

from app.models import HealthcareDocument, PatientProfile, Prescription

logger = logging.getLogger(__name__)

MAX_UPLOAD_SIZE_BYTES: Final = 10 * 1024 * 1024
MAX_IMAGE_DIMENSION: Final = 10_000
MAX_IMAGE_PIXELS: Final = 25_000_000
MAX_PDF_PAGES: Final = 100
DEFAULT_STORAGE_DIR: Final = Path(__file__).resolve().parents[2] / "uploads" / "prescriptions"

_IMAGE_FORMATS: Final = {
    ".png": ("PNG", "image/png", ".png"),
    ".jpg": ("JPEG", "image/jpeg", ".jpg"),
    ".jpeg": ("JPEG", "image/jpeg", ".jpg"),
    ".gif": ("GIF", "image/gif", ".gif"),
    ".webp": ("WEBP", "image/webp", ".webp"),
}


class PrescriptionUploadError(Exception):
    """Base class for safe, expected prescription upload errors."""


class UnsupportedUploadExtensionError(PrescriptionUploadError):
    """The filename extension is not supported."""


class InvalidUploadError(PrescriptionUploadError):
    """The upload is empty or is not a valid supported document."""


class UploadTooLargeError(PrescriptionUploadError):
    """The upload exceeds the configured size limit."""


class PatientProfileNotFoundError(PrescriptionUploadError):
    """The requested profile is missing or is not owned by this user."""


class UploadStorageError(PrescriptionUploadError):
    """Private file storage failed."""


def _validate_image(content: bytes, suffix: str) -> tuple[str, str]:
    """Decode and verify an image, its extension, and resource limits."""
    expected_format, media_type, storage_suffix = _IMAGE_FORMATS[suffix]
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(content)) as image:
                detected_format = image.format
                width, height = image.size
                if getattr(image, "n_frames", 1) > 1:
                    raise InvalidUploadError("Animated images are not supported")
                if (
                    width <= 0
                    or height <= 0
                    or width > MAX_IMAGE_DIMENSION
                    or height > MAX_IMAGE_DIMENSION
                    or width * height > MAX_IMAGE_PIXELS
                ):
                    raise InvalidUploadError("Image dimensions exceed the supported limit")
                image.verify()

            # verify() checks structure but does not decode every pixel. Reopen and
            # load the image to reject truncated or corrupt image data.
            with Image.open(BytesIO(content)) as image:
                image.load()
                if image.format != detected_format:
                    raise InvalidUploadError("Image format validation failed")
    except InvalidUploadError:
        raise
    except (
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        ValueError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ):
        raise InvalidUploadError("Uploaded image is malformed or unsupported") from None

    if detected_format != expected_format:
        raise InvalidUploadError("File content does not match its extension")
    return media_type, storage_suffix


def _validate_pdf(content: bytes) -> tuple[str, str]:
    """Parse the PDF structure and enforce encryption and page-count policy."""
    try:
        reader = PdfReader(BytesIO(content), strict=True)
        if reader.is_encrypted:
            raise InvalidUploadError("Encrypted PDF files are not supported")
        page_count = len(reader.pages)
        if page_count < 1:
            raise InvalidUploadError("PDF must contain at least one page")
        if page_count > MAX_PDF_PAGES:
            raise InvalidUploadError("PDF page count exceeds the supported limit")
    except InvalidUploadError:
        raise
    except Exception:
        # Parser exceptions can include source details; callers only receive a
        # generic validation result and no parser message is logged.
        raise InvalidUploadError("Uploaded PDF is malformed or unreadable") from None
    return "application/pdf", ".pdf"


def _validated_file(filename: str, content: bytes) -> tuple[str, str]:
    """Validate the extension against a real image decode or PDF parse."""
    suffix = Path(filename.replace("\\", "/")).suffix.lower()
    if suffix == ".pdf":
        return _validate_pdf(content)
    if suffix not in _IMAGE_FORMATS:
        raise UnsupportedUploadExtensionError("Unsupported file extension")
    return _validate_image(content, suffix)


def _safe_original_filename(filename: str) -> str:
    """Retain a bounded display name without using it as a storage path."""
    basename = Path(filename.replace("\\", "/")).name
    cleaned = re.sub(r"[\x00-\x1f\x7f]", "", basename).strip()
    return (cleaned or "prescription-upload")[:255]


def _cleanup_file(path: Path, *, reason: str) -> None:
    """Attempt file removal without allowing cleanup errors to mask the cause."""
    try:
        path.unlink(missing_ok=True)
    except Exception as exc:
        logger.warning(
            "Could not remove temporary prescription upload after %s failure (errno=%s)",
            reason,
            getattr(exc, "errno", None),
        )


def _write_private_file(storage_dir: Path, extension: str, content: bytes) -> tuple[str, Path]:
    """Create a random private file and clean partial writes on any failure."""
    path: Path | None = None
    descriptor: int | None = None
    try:
        storage_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(storage_dir, 0o700)
        storage_name = f"{uuid.uuid4().hex}{extension}"
        path = storage_dir / storage_name
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as destination:
            descriptor = None  # The file object now owns the descriptor.
            destination.write(content)
            destination.flush()
        return storage_name, path
    except Exception:
        if descriptor is not None:
            try:
                os.close(descriptor)
            except OSError as exc:
                logger.warning("Could not close prescription upload descriptor (errno=%s)", exc.errno)
        if path is not None:
            _cleanup_file(path, reason="storage write")
        raise UploadStorageError("Private file storage failed") from None


def create_prescription_upload(
    db: Session,
    owner_user_id: uuid.UUID,
    patient_profile_id: uuid.UUID,
    original_filename: str,
    content: bytes,
    *,
    storage_dir: Path | None = None,
) -> tuple[Prescription, HealthcareDocument]:
    """Save a validated prescription and source document with cleanup on failure."""
    if not content:
        raise InvalidUploadError("Uploaded file is empty")
    if len(content) > MAX_UPLOAD_SIZE_BYTES:
        raise UploadTooLargeError("Uploaded file exceeds the size limit")
    media_type, extension = _validated_file(original_filename, content)

    owned_profile_id = db.scalar(
        select(PatientProfile.id).where(
            PatientProfile.id == patient_profile_id,
            PatientProfile.owner_user_id == owner_user_id,
        )
    )
    if owned_profile_id is None:
        raise PatientProfileNotFoundError("Patient profile not found")

    storage_key, stored_path = _write_private_file(storage_dir or DEFAULT_STORAGE_DIR, extension, content)
    prescription = Prescription(
        id=uuid.uuid4(),
        patient_profile_id=patient_profile_id,
        created_by_user_id=owner_user_id,
    )
    document = HealthcareDocument(
        id=uuid.uuid4(),
        patient_profile_id=patient_profile_id,
        uploaded_by_user_id=owner_user_id,
        document_type="prescription",
        storage_key=storage_key,
        original_filename=_safe_original_filename(original_filename),
        media_type=media_type,
        byte_size=len(content),
        sha256=hashlib.sha256(content).hexdigest(),
        prescription_id=prescription.id,
    )
    try:
        db.add(prescription)
        db.add(document)
        db.commit()
    except Exception:
        try:
            db.rollback()
        except Exception:
            logger.warning("Prescription upload transaction rollback failed")
        _cleanup_file(stored_path, reason="database persistence")
        raise
    return prescription, document


def list_prescriptions(
    db: Session,
    owner_user_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
) -> list[Prescription]:
    """List prescriptions only for profiles owned by the authenticated user."""
    statement = (
        select(Prescription)
        .join(PatientProfile, PatientProfile.id == Prescription.patient_profile_id)
        .options(selectinload(Prescription.documents))
        .where(PatientProfile.owner_user_id == owner_user_id)
        .order_by(Prescription.created_at.desc(), Prescription.id)
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(statement).all())


def get_prescription(
    db: Session,
    owner_user_id: uuid.UUID,
    prescription_id: uuid.UUID,
) -> Prescription | None:
    """Return one prescription only if its patient profile is owned by the user."""
    statement = (
        select(Prescription)
        .join(PatientProfile, PatientProfile.id == Prescription.patient_profile_id)
        .options(selectinload(Prescription.documents))
        .where(
            Prescription.id == prescription_id,
            PatientProfile.owner_user_id == owner_user_id,
        )
    )
    return db.scalar(statement)


def get_prescription_document(
    db: Session,
    owner_user_id: uuid.UUID,
    prescription_id: uuid.UUID,
) -> HealthcareDocument | None:
    """Return a document only after checking its prescription's profile owner."""
    statement = (
        select(HealthcareDocument)
        .join(
            Prescription,
            and_(
                HealthcareDocument.prescription_id == Prescription.id,
                HealthcareDocument.patient_profile_id == Prescription.patient_profile_id,
            ),
        )
        .join(PatientProfile, PatientProfile.id == Prescription.patient_profile_id)
        .where(
            Prescription.id == prescription_id,
            PatientProfile.owner_user_id == owner_user_id,
        )
        .order_by(HealthcareDocument.created_at.desc(), HealthcareDocument.id)
        .limit(1)
    )
    return db.scalar(statement)


def open_document_descriptor(
    document: HealthcareDocument,
    *,
    storage_dir: Path | None = None,
) -> tuple[int, int] | None:
    """Open a generated document filename relative to the private directory FD.

    The returned file descriptor belongs to the caller and must be closed after
    streaming. No pathname is returned to the API layer.
    """
    root = storage_dir or DEFAULT_STORAGE_DIR
    if re.fullmatch(r"[0-9a-f]{32}\.(?:pdf|png|jpg|gif|webp)", document.storage_key) is None:
        return None

    directory_fd: int | None = None
    file_fd: int | None = None
    try:
        if os.open not in os.supports_dir_fd:
            return None
        directory_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
        directory_flags |= getattr(os, "O_NOFOLLOW", 0)
        directory_fd = os.open(root, directory_flags)
        file_flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        file_fd = os.open(document.storage_key, file_flags, dir_fd=directory_fd)
        metadata = os.fstat(file_fd)
        if not stat.S_ISREG(metadata.st_mode):
            os.close(file_fd)
            file_fd = None
            return None
        result = (file_fd, metadata.st_size)
        file_fd = None  # Ownership transfers to the caller.
        return result
    except (OSError, RuntimeError, ValueError, TypeError):
        return None
    finally:
        if file_fd is not None:
            try:
                os.close(file_fd)
            except OSError:
                pass
        if directory_fd is not None:
            try:
                os.close(directory_fd)
            except OSError:
                pass
