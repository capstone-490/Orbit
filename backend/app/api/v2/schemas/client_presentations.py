from datetime import datetime
from typing import Literal

from app.api.v2.schemas.base import RequestSchema, ResponseSchema


class ClientPresentationStatusUpdate(RequestSchema):
    status: Literal["not_started", "in_progress", "completed"]


class ClientPresentationResponse(ResponseSchema):
    slug: str
    name: str
    stage: str
    deck_url: str | None
    status: Literal["not_started", "in_progress", "completed"]
    completed_at: datetime | None
    updated_at: datetime | None


class ClientPresentationStatusResponse(ResponseSchema):
    status: Literal["not_started", "in_progress", "completed"]
    completed_at: datetime | None
    updated_at: datetime | None
