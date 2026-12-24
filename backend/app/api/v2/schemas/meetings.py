from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import Field

from app.api.v2.schemas.base import RequestSchema, ResponseSchema, TimeSlotInput
from app.api.v2.schemas.tasks import TaskResponse
from app.domain.enums import MeetingCompletionStatus, MeetingMode, OnboardingStage


class MeetingCreateRequest(TimeSlotInput):
    title: str = Field(min_length=1, max_length=200)
    client_id: UUID | None = None
    meeting_mode: MeetingMode = MeetingMode.VIDEO
    category: str | None = Field(default=None, max_length=100)
    agenda: str | None = Field(default=None, max_length=5000)
    location_or_platform: str | None = Field(default=None, max_length=150)
    is_busy: bool = True
    create_google_meet: bool = False


class MeetingRescheduleRequest(TimeSlotInput):
    pass


class MeetingStatusUpdateRequest(RequestSchema):
    completion_status: MeetingCompletionStatus


class MeetingResponse(ResponseSchema):
    id: UUID
    client_id: UUID | None
    advisor_membership_id: UUID | None
    title: str
    category: str | None
    agenda: str | None
    meeting_mode: MeetingMode
    location_or_platform: str | None
    meeting_url: str | None
    meeting_code: str | None
    external_event_id: str | None
    is_busy: bool
    scheduled_at: datetime
    ends_at: datetime
    duration_minutes: int
    completion_status: MeetingCompletionStatus
    created_at: datetime | None
    updated_at: datetime | None


class MeetingListItemResponse(MeetingResponse):
    client_display_name: str | None = None
    client_onboarding_stage: OnboardingStage | None = None
    linked_tasks: list[TaskResponse] = Field(default_factory=list)
