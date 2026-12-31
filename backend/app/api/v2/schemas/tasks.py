# Below 50% AI-generated code
from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from app.api.v2.schemas.base import RequestSchema, ResponseSchema
from app.domain.enums import (
    OnboardingStage,
    TaskCategory,
    TaskPriority,
    TaskStatus,
    TaskType,
)
from app.services.sla_cal import UrgencyState


class TaskCreateRequest(RequestSchema):
    title: str = Field(min_length=1, max_length=2000)
    task_type: TaskType = TaskType.GENERAL
    category: TaskCategory = TaskCategory.PRESENTATIONS
    description: str | None = Field(default=None, max_length=5000)
    client_id: UUID | None = None
    meeting_id: UUID | None = None
    priority: TaskPriority = TaskPriority.MEDIUM
    onboarding_stage: OnboardingStage | None = None
    due_at: AwareDatetime | None = None
    task_status: TaskStatus = TaskStatus.TODO
    last_contacted_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def validate_follow_up_fields(self) -> TaskCreateRequest:
        if self.task_type == TaskType.FOLLOW_UP:
            missing = [
                name
                for name, val in (
                    ("client_id", self.client_id),
                    ("onboarding_stage", self.onboarding_stage),
                    ("due_at", self.due_at),
                )
                if val is None
            ]
            if missing:
                raise ValueError(f"Follow-up tasks require: {', '.join(missing)}.")
        return self


class TaskUpdateRequest(RequestSchema):
    title: str | None = Field(default=None, min_length=1, max_length=2000)
    category: TaskCategory | None = None
    description: str | None = Field(default=None, max_length=5000)
    meeting_id: UUID | None = None
    priority: TaskPriority | None = None
    onboarding_stage: OnboardingStage | None = None
    due_at: AwareDatetime | None = None
    task_status: TaskStatus | None = None
    expected_version: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def validate_update_fields(self) -> TaskUpdateRequest:
        if not (self.model_fields_set - {"expected_version"}):
            raise ValueError("At least one task field must be provided for update.")
        for field in ("title", "category", "priority", "task_status"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"'{field}' cannot be null.")
        return self


class TaskResponse(ResponseSchema):
    id: UUID
    client_id: UUID | None
    meeting_id: UUID | None
    advisor_membership_id: UUID | None
    task_type: TaskType
    category: TaskCategory
    title: str
    description: str | None
    priority: TaskPriority
    onboarding_stage: OnboardingStage | None
    due_at: datetime | None
    task_status: TaskStatus
    completed_at: datetime | None
    version: int
    created_at: datetime | None
    updated_at: datetime | None
    client_display_name: str | None = None
    client_last_contacted_at: datetime | None = None
    urgency_state: UrgencyState | None = None
    urgency_color: str | None = None


class PriorityActionItemResponse(ResponseSchema):
    task_id: UUID
    client_id: UUID
    client_name: str
    title: str
    onboarding_stage: OnboardingStage | None
    due_date: date
    priority: TaskPriority
    task_status: TaskStatus
    urgency: str
    days_until_due: int
    urgency_reason: str


class PriorityActionsListResponse(ResponseSchema):
    items: list[PriorityActionItemResponse]
    total: int
