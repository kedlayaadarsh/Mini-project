"""Authenticated dashboard aggregate endpoint."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.database.session import get_db
from app.models import User
from app.schemas.dashboard import DashboardSummary
from app.services.dashboard_service import dashboard_summary

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardSummary)
def read_dashboard(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    try:
        return dashboard_summary(db, current_user.id)
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Internal server error") from None
