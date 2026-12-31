"""Pydantic request and response schemas for authentication."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


def normalize_email(value: Any) -> Any:
    """Trim and lowercase email input before Pydantic validates its format."""
    if isinstance(value, str):
        return value.strip().lower()
    return value


class EmailNormalizedSchema(BaseModel):
    """Reusable base for schemas that accept an email address."""

    @field_validator("email", mode="before", check_fields=False)
    @classmethod
    def normalize_email_field(cls, value: Any) -> Any:
        return normalize_email(value)


class UserRegister(EmailNormalizedSchema):
    email: EmailStr
    password: str = Field(min_length=8)
    display_name: str | None = Field(default=None, max_length=200)

    model_config = ConfigDict(extra="forbid")


class UserLogin(EmailNormalizedSchema):
    email: EmailStr
    password: str

    model_config = ConfigDict(extra="forbid")


class UserResponse(EmailNormalizedSchema):
    id: UUID
    email: EmailStr
    display_name: str | None = None
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"

    model_config = ConfigDict(extra="forbid")
