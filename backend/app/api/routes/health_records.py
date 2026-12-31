"""Authenticated unified health-record timeline endpoint."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.database.session import get_db
from app.models import User
from app.schemas.health_record import HealthRecordItem
from app.services.health_record_service import list_health_records

router = APIRouter(prefix="/health-records", tags=["health records"])
RecordType = Literal["prescription", "medicine", "reminder", "reminder_action", "appointment", "document", "healthcare_record"]


@router.get("", response_model=list[HealthRecordItem])
def read_health_records(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    q: str | None = Query(default=None, max_length=200),
    record_type: RecordType | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user),
):
    if date_from and date_to and date_to < date_from:
        raise HTTPException(status_code=422, detail="date_to must be on or after date_from")
    try:
        return list_health_records(db, current_user.id, limit=limit, offset=offset, query=q, record_type=record_type, date_from=date_from, date_to=date_to)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Internal server error") from None
