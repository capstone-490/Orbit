from __future__ import annotations

from uuid import UUID

from pydantic import EmailStr, Field, field_validator

from app.api.v2.schemas.base import (
    RequestSchema,
    ResponseSchema,
    validate_iana_timezone,
)


class AdvisorRegisterRequest(RequestSchema):
    display_name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    organization_name: str | None = Field(default=None, min_length=1, max_length=150)
    timezone: str = Field(default="America/Toronto", min_length=1, max_length=64)

    @field_validator("display_name")
    @classmethod
    def strip_display_name(cls, v: str) -> str:
        clean = v.strip()
        if not clean:
            raise ValueError("display_name cannot be empty.")
        return clean

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, v: str) -> str:
        return validate_iana_timezone(v)


class LoginRequest(RequestSchema):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ForgotPasswordRequest(RequestSchema):
    email: EmailStr


class ResetPasswordRequest(RequestSchema):
    token: str = Field(min_length=20, max_length=256)
    password: str = Field(min_length=12, max_length=128)


class AdvisorSessionResponse(ResponseSchema):
    identity_id: UUID
    organization_id: UUID
    subscription_id: UUID
    membership_id: UUID
    advisor_profile_id: UUID
    email: EmailStr
    display_name: str
    timezone: str


class LoginResponse(ResponseSchema):
    expires_in: int
    advisor: AdvisorSessionResponse


class MessageResponse(ResponseSchema):
    message: str
