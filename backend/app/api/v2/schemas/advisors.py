from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import Field, field_validator

from app.api.v2.schemas.base import (
    RequestSchema,
    ResponseSchema,
    validate_iana_timezone,
)


class AdvisorProfileUpdateRequest(RequestSchema):
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    license_number: str | None = Field(default=None, max_length=80)
    jurisdictions: list[str] | None = None
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    booking_enabled: bool | None = None

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, v: str | None) -> str | None:
        return validate_iana_timezone(v) if v is not None else None


class AdvisorProfileResponse(ResponseSchema):
    id: UUID
    organization_id: UUID
    membership_id: UUID
    display_name: str
    license_number: str | None
    jurisdictions: tuple[str, ...]
    supervisory_membership_id: UUID | None
    timezone: str
    booking_enabled: bool
    created_at: datetime | None
    updated_at: datetime | None


class AdvisorBookingLinkResponse(ResponseSchema):
    id: UUID
    public_token: str
    title: str
    meeting_type_slug: str
    meeting_type_title: str
    duration_minutes: int
    expires_at: datetime
