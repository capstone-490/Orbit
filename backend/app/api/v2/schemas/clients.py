# AI-generated changes for client chat; existing code retained.
# Below 50% AI-generated
from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import EmailStr, Field, field_validator

from app.api.v2.schemas.base import (
    RequestSchema,
    ResponseSchema,
    validate_north_american_phone,
)
from app.domain.enums import ClientStatus, OnboardingStage


class _ClientMutableFields(RequestSchema):
    email: EmailStr | None = None
    phone: str | None = None
    address: str | None = None
    date_of_birth: date | None = None
    occupation: str | None = None
    onboarding_stage: OnboardingStage | None = None

    @field_validator("address", "occupation", mode="before")
    @classmethod
    def empty_string_to_none(cls, v: object) -> object:
        if isinstance(v, str) and v.strip() == "":
            return None
        return v

    @field_validator("phone")
    @classmethod
    def check_phone(cls, v: str | None) -> str | None:
        return validate_north_american_phone(v)


class ClientCreateRequest(_ClientMutableFields):
    display_name: str = Field(min_length=1, max_length=200)


class ClientUpdateRequest(_ClientMutableFields):
    display_name: str | None = Field(default=None, min_length=1, max_length=200)
    last_contacted_at: datetime | None = None
    status: ClientStatus | None = None


class ClientResponse(ResponseSchema):
    id: UUID
    organization_id: UUID
    subscription_id: UUID
    display_name: str
    email: str | None
    phone: str | None
    address: str | None
    date_of_birth: date | None
    age: int | None
    last_contacted_at: datetime | None
    occupation: str | None
    onboarding_stage: OnboardingStage | None
    primary_advisor_membership_id: UUID | None
    status: ClientStatus
    created_at: datetime | None
    updated_at: datetime | None


class ClientChatRequest(RequestSchema):
    question: str = Field(min_length=1, max_length=2000)

    @field_validator("question", mode="before")
    @classmethod
    def strip_question(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class ClientChatResponse(ResponseSchema):
    answer: str


class TimelineItemResponse(ResponseSchema):
    id: UUID
    kind: Literal["meeting", "note", "follow_up", "task"]
    title: str
    occurred_at: datetime
    status: str | None = None
    summary: str | None = None
