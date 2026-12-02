from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import Field

from app.api.v2.schemas.base import RequestSchema, ResponseSchema


class NoteCreateRequest(RequestSchema):
    title: str = Field(min_length=1, max_length=250)
    content: str = Field(min_length=1, max_length=20_000)


class NoteUpdateRequest(RequestSchema):
    title: str | None = Field(default=None, min_length=1, max_length=250)
    content: str | None = Field(default=None, min_length=1, max_length=20_000)


class NoteResponse(ResponseSchema):
    id: UUID
    client_id: UUID
    title: str
    content: str
    version: int
    author_membership_id: UUID | None
    author_agent_id: UUID | None
    created_at: datetime | None
    updated_at: datetime | None
