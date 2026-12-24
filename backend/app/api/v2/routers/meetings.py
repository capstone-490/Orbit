# 50% or more AI-generated code

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import AwareDatetime

from app.api.v2.schemas.meetings import (
    MeetingCreateRequest,
    MeetingListItemResponse,
    MeetingRescheduleRequest,
    MeetingResponse,
    MeetingStatusUpdateRequest,
)
from app.api.v2.schemas.notes import NoteResponse
from app.api.v2.schemas.tasks import TaskResponse
from app.dependencies.authentication import AuthPrincipal, get_current_principal
from app.dependencies.uow import get_clock, get_meeting_service
from app.domain.enums import MeetingCompletionStatus
from app.domain.structs import TimeWindow
from app.services.meetings import MeetingService

router = APIRouter(prefix="/meetings", tags=["Meetings"])


@router.get("", response_model=list[MeetingListItemResponse])
async def list_meetings(
    client_id: UUID | None = None,
    completion_status: MeetingCompletionStatus | None = None,
    start_after: AwareDatetime | None = Query(
        default=None,
        description="Return meetings overlapping or ending after this ISO-8601 timestamp.",
    ),
    end_before: AwareDatetime | None = Query(
        default=None,
        description="Return meetings starting strictly before this ISO-8601 timestamp.",
    ),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: AuthPrincipal = Depends(get_current_principal),
    service: MeetingService = Depends(get_meeting_service),
) -> list[MeetingListItemResponse]:
    items = await service.list_meetings(
        principal,
        client_id=client_id,
        completion_status=completion_status,
        start_after=start_after,
        end_before=end_before,
        limit=limit,
        offset=offset,
    )
    return [
        MeetingListItemResponse(
            **MeetingResponse.model_validate(item.meeting).model_dump(),
            client_display_name=item.client_display_name,
            client_onboarding_stage=item.client_onboarding_stage,
            linked_tasks=[
                TaskResponse.model_validate(task) for task in item.linked_tasks
            ],
        )
        for item in items
    ]


@router.post("", response_model=MeetingResponse, status_code=status.HTTP_201_CREATED)
async def create_meeting(
    payload: MeetingCreateRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: MeetingService = Depends(get_meeting_service),
) -> MeetingResponse:
    meeting = await service.create_meeting(
        principal,
        title=payload.title,
        scheduled_window=TimeWindow(payload.start_at, payload.end_at),
        client_id=payload.client_id,
        meeting_mode=payload.meeting_mode,
        category=payload.category,
        agenda=payload.agenda,
        location_or_platform=payload.location_or_platform,
        is_busy=payload.is_busy,
        create_google_meet=payload.create_google_meet,
    )
    return MeetingResponse.model_validate(meeting)


@router.get("/{meeting_id}", response_model=MeetingResponse)
async def get_meeting(
    meeting_id: UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: MeetingService = Depends(get_meeting_service),
) -> MeetingResponse:
    meeting = await service.get_meeting(principal, meeting_id=meeting_id)
    return MeetingResponse.model_validate(meeting)


@router.get("/{meeting_id}/briefing-notes", response_model=list[NoteResponse])
async def get_meeting_briefing_notes(
    meeting_id: UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: MeetingService = Depends(get_meeting_service),
) -> list[NoteResponse]:
    notes = await service.get_briefing_notes(principal, meeting_id=meeting_id)
    return [NoteResponse.model_validate(n) for n in notes]


@router.patch("/{meeting_id}/reschedule", response_model=MeetingResponse)
async def reschedule_meeting(
    meeting_id: UUID,
    payload: MeetingRescheduleRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: MeetingService = Depends(get_meeting_service),
    now: datetime = Depends(get_clock),
) -> MeetingResponse:
    meeting = await service.reschedule_meeting(
        principal,
        meeting_id=meeting_id,
        new_window=TimeWindow(payload.start_at, payload.end_at),
        now=now,
    )
    return MeetingResponse.model_validate(meeting)


@router.patch("/{meeting_id}/status", response_model=MeetingResponse)
async def update_meeting_status(
    meeting_id: UUID,
    payload: MeetingStatusUpdateRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: MeetingService = Depends(get_meeting_service),
    now: datetime = Depends(get_clock),
) -> MeetingResponse:
    meeting = await service.update_completion_status(
        principal,
        meeting_id=meeting_id,
        completion_status=payload.completion_status,
        now=now,
    )
    return MeetingResponse.model_validate(meeting)


@router.delete("/{meeting_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_meeting(
    meeting_id: UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: MeetingService = Depends(get_meeting_service),
    now: datetime = Depends(get_clock),
) -> Response:
    await service.delete_meeting(principal, meeting_id=meeting_id, now=now)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
