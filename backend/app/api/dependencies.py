"""Reusable API dependencies for authenticated requests."""

from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.database.session import get_db
from app.models import User

_bearer_scheme = HTTPBearer(auto_error=False)
_AUTHENTICATION_DETAIL = "Invalid authentication credentials"


def _authentication_error() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=_AUTHENTICATION_DETAIL,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Resolve an active user from a valid bearer access token."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _authentication_error()

    try:
        claims = decode_access_token(credentials.credentials)
    except ValueError:
        raise _authentication_error() from None

    subject = claims.get("sub")
    try:
        user_id = UUID(subject) if isinstance(subject, str) else None
    except (ValueError, TypeError, AttributeError):
        raise _authentication_error() from None
    if user_id is None:
        raise _authentication_error()

    try:
        user = db.scalar(select(User).where(User.id == user_id))
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        ) from None

    if user is None or not user.is_active:
        raise _authentication_error()
    return user
