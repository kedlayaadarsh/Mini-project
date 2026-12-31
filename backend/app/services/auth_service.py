"""Database-backed authentication operations."""

from __future__ import annotations

import secrets
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password, verify_password
from app.models import User
from app.schemas.auth import UserRegister
from app.services.patient_service import create_self_patient_profile_record

EMAIL_UNIQUE_INDEX_NAME = "uq_users_email_lower"
_UNIQUE_VIOLATION_SQLSTATE = "23505"
_DUMMY_PASSWORD_HASH = hash_password(secrets.token_urlsafe(32))


class DuplicateEmailError(ValueError):
    """Raised when a registration email is already in use."""


class AuthenticationError(ValueError):
    """Generic error for credentials that cannot authenticate."""


def _is_duplicate_email_error(error: IntegrityError) -> bool:
    """Recognize only PostgreSQL's named case-insensitive email unique index."""
    driver_error = error.orig
    sqlstate = getattr(driver_error, "sqlstate", None) or getattr(driver_error, "pgcode", None)
    diagnostics = getattr(driver_error, "diag", None)
    constraint_name = getattr(diagnostics, "constraint_name", None)
    return sqlstate == _UNIQUE_VIOLATION_SQLSTATE and constraint_name == EMAIL_UNIQUE_INDEX_NAME


def register_user(db: Session, user_data: UserRegister) -> User:
    """Create and return a user with a normalized email and Argon2 hash."""
    normalized_email = str(user_data.email).strip().lower()
    try:
        existing_user = db.scalar(select(User).where(func.lower(User.email) == normalized_email))
        if existing_user is not None:
            raise DuplicateEmailError("An account with this email already exists")

        user = User(
            email=normalized_email,
            password_hash=hash_password(user_data.password),
            display_name=user_data.display_name,
        )
        db.add(user)
        db.add(create_self_patient_profile_record(user))
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _is_duplicate_email_error(exc):
            raise DuplicateEmailError("An account with this email already exists") from None
        raise
    except Exception:
        db.rollback()
        raise

    # The transaction is committed; a refresh failure cannot be rolled back.
    db.refresh(user)
    return user


def authenticate_user(db: Session, email: str, password: str) -> User:
    """Authenticate credentials, using one generic error for every rejection."""
    normalized_email = email.strip().lower()
    user = db.scalar(select(User).where(func.lower(User.email) == normalized_email))
    password_hash = user.password_hash if user is not None else _DUMMY_PASSWORD_HASH
    password_matches = verify_password(password, password_hash)
    if user is None or not password_matches or not user.is_active:
        raise AuthenticationError("Invalid email or password")
    return user


def create_user_token(user: User) -> str:
    """Create an access token whose subject is the user's UUID string."""
    user_id = user.id
    if not isinstance(user_id, UUID):
        raise ValueError("User must have a persisted UUID before token creation")
    return create_access_token(str(user_id))
