from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from app.api.v2.schemas.base import RequestSchema, ResponseSchema
from app.domain.enums import GoalDuration, GoalStatus


class GoalTypeResponse(ResponseSchema):
    code: str
    name: str
    duration: GoalDuration
    category: str


class GoalCreateItem(RequestSchema):
    duration: GoalDuration
    goal_type: str | None = Field(default=None, max_length=100)
    name: str | None = Field(default=None, max_length=255)

    @field_validator("goal_type")
    @classmethod
    def normalize_goal_type(cls, value: str | None) -> str | None:
        if value is None:
            return None
        clean = value.strip().lower()
        return clean or None

    @model_validator(mode="after")
    def require_name_for_custom(self) -> GoalCreateItem:
        if self.goal_type is None or self.goal_type == "other":
            clean = (self.name or "").strip()
            if not clean:
                raise ValueError("A description is required for Other goals.")
            self.name = clean
        return self


class GoalsCreateRequest(RequestSchema):
    goals: list[GoalCreateItem] = Field(min_length=1, max_length=50)


class GoalResponse(ResponseSchema):
    id: UUID
    client_id: UUID
    name: str
    duration: GoalDuration | None
    goal_type: str | None
    category: str | None
    status: GoalStatus
    created_at: datetime | None
    updated_at: datetime | None
