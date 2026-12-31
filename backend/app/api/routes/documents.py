"""Authenticated private healthcare document APIs."""

import logging
import os
from pathlib import Path
from typing import Literal
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.database.session import get_db
from app.models import User
from app.schemas.document import HealthcareDocumentResponse, HealthcareDocumentUpdate
from app.services.document_service import (
    DocumentAppointmentNotFoundError,
    DocumentNotFoundError,
    DocumentProfileNotFoundError,
    create_document,
    delete_document,
    get_document,
    list_documents,
    open_owned_document,
    update_document,
)
from app.services.prescription_service import (
    InvalidUploadError,
    MAX_UPLOAD_SIZE_BYTES,
    UploadTooLargeError,
    UploadStorageError,
    UnsupportedUploadExtensionError,
)

router = APIRouter(prefix="/documents", tags=["healthcare documents"])
logger = logging.getLogger(__name__)


class _PrivateDocumentStream(StreamingResponse):
    """Stream an already-open descriptor and close it on completion or error."""

    def __init__(self, descriptor: int, size: int, media_type: str, filename: str, *, inline: bool):
        self.handle = None
        try:
            self.handle = os.fdopen(descriptor, "rb", closefd=True)
            disposition = "inline" if inline else "attachment"
            headers = {
                "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(filename, safe='')}",
                "Content-Length": str(size),
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            }

            def chunks():
                try:
                    while chunk := self.handle.read(64 * 1024):
                        yield chunk
                finally:
                    self.handle.close()

            super().__init__(chunks(), media_type=media_type, headers=headers)
        except Exception:
            if self.handle is not None:
                self.handle.close()
            else:
                os.close(descriptor)
            raise

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.handle.close()


def _database_error() -> HTTPException:
    return HTTPException(status_code=500, detail="Internal server error")


def _stream(db: Session, owner: User, document_id: UUID, inline: bool):
    try:
        document, opened = open_owned_document(db, owner.id, document_id)
    except SQLAlchemyError:
        raise _database_error() from None
    if document is None or opened is None:
        raise HTTPException(status_code=404, detail="Document not found")
    descriptor, size = opened
    filename = Path(document.original_filename.replace("\\", "/")).name.replace("\r", "").replace("\n", "") or "healthcare-document"
    try:
        return _PrivateDocumentStream(descriptor, size, document.media_type, filename, inline=inline)
    except Exception:
        raise HTTPException(status_code=500, detail="Internal server error") from None


@router.post("", response_model=HealthcareDocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    patient_profile_id: UUID = Form(...),
    document_type: Literal["lab_report", "blood_report", "scan_report", "discharge_summary", "consultation_document", "bill", "other"] = Form(...),
    title: str | None = Form(default=None, max_length=250),
    facility_name: str | None = Form(default=None, max_length=250),
    visit_date: str | None = Form(default=None),
    appointment_id: UUID | None = Form(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from datetime import date
    try:
        content = await file.read(MAX_UPLOAD_SIZE_BYTES + 1)
        parsed_date = date.fromisoformat(visit_date) if visit_date else None
        return create_document(
            db, current_user.id, patient_profile_id, file.filename or "healthcare-document",
            content, document_type=document_type, title=title, facility_name=facility_name,
            visit_date=parsed_date, appointment_id=appointment_id,
        )
    except DocumentProfileNotFoundError:
        raise HTTPException(status_code=404, detail="Patient profile not found") from None
    except DocumentAppointmentNotFoundError:
        raise HTTPException(status_code=404, detail="Appointment not found") from None
    except UnsupportedUploadExtensionError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from None
    except (InvalidUploadError, UploadTooLargeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    except UploadStorageError:
        raise HTTPException(status_code=500, detail="Document storage failed") from None
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid document metadata") from None
    except SQLAlchemyError:
        raise _database_error() from None
    finally:
        await file.close()


@router.get("", response_model=list[HealthcareDocumentResponse])
def read_documents(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    q: str | None = Query(default=None, max_length=200),
    document_type: str | None = Query(default=None, max_length=40),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user),
):
    from datetime import date
    try:
        parsed_from = date.fromisoformat(date_from) if date_from else None
        parsed_to = date.fromisoformat(date_to) if date_to else None
        if parsed_from and parsed_to and parsed_to < parsed_from:
            raise HTTPException(status_code=422, detail="date_to must be on or after date_from")
        return list_documents(
            db, current_user.id, limit=limit, offset=offset, query=q,
            document_type=document_type,
            date_from=parsed_from,
            date_to=parsed_to,
        )
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid date filter") from None
    except SQLAlchemyError:
        raise _database_error() from None


@router.get("/{document_id}", response_model=HealthcareDocumentResponse)
def read_document(document_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        document = get_document(db, current_user.id, document_id)
    except SQLAlchemyError:
        raise _database_error() from None
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return document


@router.get("/{document_id}/download", response_class=StreamingResponse)
def download_document(document_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return _stream(db, current_user, document_id, False)


@router.get("/{document_id}/preview", response_class=StreamingResponse)
def preview_document(document_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return _stream(db, current_user, document_id, True)


@router.patch("/{document_id}", response_model=HealthcareDocumentResponse)
def edit_document(document_id: UUID, payload: HealthcareDocumentUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        return update_document(db, current_user.id, document_id, payload)
    except DocumentNotFoundError:
        raise HTTPException(status_code=404, detail="Document not found") from None
    except DocumentAppointmentNotFoundError:
        raise HTTPException(status_code=404, detail="Appointment not found") from None
    except SQLAlchemyError:
        raise _database_error() from None


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_document(document_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        delete_document(db, current_user.id, document_id)
    except DocumentNotFoundError:
        raise HTTPException(status_code=404, detail="Document not found") from None
    except SQLAlchemyError:
        raise _database_error() from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
