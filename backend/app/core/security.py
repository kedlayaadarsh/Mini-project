"""Reusable password hashing and JWT helpers for authentication services."""

from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError
from jwt.exceptions import PyJWTError

from app.core.config import settings

_password_hasher = PasswordHasher(type=Type.ID)


def hash_password(password: str) -> str:
    """Hash a plain-text password with Argon2id.

    The returned value is an encoded Argon2 hash suitable for storing in the
    user's ``password_hash`` column. The input password is never logged.
    """
    return _password_hasher.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Return whether a plain-text password matches an encoded Argon2 hash.

    Invalid or malformed hashes return ``False``. Passwords and hashes are
    never logged or included in returned error details.
    """
    try:
        return _password_hasher.verify(hashed_password, plain_password)
    except (VerificationError, InvalidHashError, TypeError):
        return False


def create_access_token(subject: str) -> str:
    """Create a signed JWT access token for a non-empty subject identifier."""
    if not isinstance(subject, str) or not subject.strip():
        raise ValueError("Access token subject must be a non-empty string")

    issued_at = datetime.now(timezone.utc)
    expires_at = issued_at + timedelta(minutes=settings.access_token_expire_minutes)
    claims = {
        "sub": subject,
        "iat": issued_at,
        "exp": expires_at,
    }
    return jwt.encode(
        claims,
        settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )


def decode_access_token(token: str) -> dict:
    """Validate and decode a JWT, raising a generic error for invalid tokens."""
    try:
        if not isinstance(token, str) or not token:
            raise ValueError
        claims = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "iat", "exp"]},
        )
        subject = claims.get("sub")
        if not isinstance(subject, str) or not subject.strip():
            raise ValueError
        return claims
    except (PyJWTError, TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Invalid or expired access token") from None
