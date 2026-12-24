# 50% or more AI-generated code
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.v2.schemas.base import validate_iana_timezone
from app.api.v2.schemas.tasks import (
    PriorityActionItemResponse,
    PriorityActionsListResponse,
    TaskCreateRequest,
    TaskResponse,
    TaskUpdateRequest,
)
from app.dependencies.authentication import AuthPrincipal, get_current_principal
from app.dependencies.uow import get_clock, get_task_service
from app.domain.entities import Task
from app.domain.enums import TaskCategory, TaskPriority, TaskStatus, TaskType
from app.domain.exceptions import ValidationDomainError
from app.services.sla_cal import (
    URGENCY_COLOR,
    compute_urgency,
    force_timezone_on_DB_return,
    get_timezone,
)
from app.services.tasks import UNSET, TaskService

router = APIRouter(prefix="/tasks", tags=["Tasks"])
priority_actions_router = APIRouter(
    prefix="/priority-actions", tags=["Priority Actions"]
)


def _serialize_task(
    task: Task,
    *,
    tz_name: str,
    now: datetime,
    client_display_name: str | None = None,
    client_last_contacted_at: datetime | None = None,
) -> TaskResponse:
    tz = get_timezone(tz_name)
    urgency = compute_urgency(
        status=task.task_status.value,
        due_date=task.due_at,
        tz=tz,
        now=now,
    )
    return TaskResponse(
        id=task.id,
        client_id=task.client_id,
        meeting_id=task.meeting_id,
        advisor_membership_id=task.advisor_membership_id,
        task_type=task.task_type,
        category=task.category,
        title=task.title,
        description=task.description,
        priority=task.priority,
        onboarding_stage=task.onboarding_stage,
        due_at=(
            force_timezone_on_DB_return(task.due_at, tz)
            if task.due_at is not None
            else None
        ),
        task_status=task.task_status,
        completed_at=task.completed_at,
        version=task.version,
        created_at=task.created_at,
        updated_at=task.updated_at,
        client_display_name=client_display_name,
        client_last_contacted_at=(
            force_timezone_on_DB_return(client_last_contacted_at, tz)
            if client_last_contacted_at is not None
            else None
        ),
        urgency_state=urgency,
        urgency_color=URGENCY_COLOR[urgency],
    )


def _validated_tz(tz_name: str) -> str:
    try:
        return validate_iana_timezone(tz_name)
    except ValueError as exc:
        raise ValidationDomainError(str(exc)) from exc


@router.get("", response_model=list[TaskResponse])
async def list_tasks(
    client_id: UUID | None = None,
    task_type: TaskType | None = None,
    category: TaskCategory | None = None,
    task_status: TaskStatus | None = None,
    priority: TaskPriority | None = None,
    user_timezone: str = Query(default="UTC"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: AuthPrincipal = Depends(get_current_principal),
    service: TaskService = Depends(get_task_service),
    now: datetime = Depends(get_clock),
) -> list[TaskResponse]:
    tz_name = _validated_tz(user_timezone)
    items = await service.list_tasks(
        principal,
        client_id=client_id,
        task_type=task_type,
        category=category,
        task_status=task_status,
        priority=priority,
        limit=limit,
        offset=offset,
    )
    return [
        _serialize_task(
            item.task,
            tz_name=tz_name,
            now=now,
            client_display_name=item.client_display_name,
            client_last_contacted_at=item.client_last_contacted_at,
        )
        for item in items
    ]


@router.post("", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
async def create_task(
    payload: TaskCreateRequest,
    user_timezone: str = Query(default="UTC"),
    principal: AuthPrincipal = Depends(get_current_principal),
    service: TaskService = Depends(get_task_service),
    now: datetime = Depends(get_clock),
) -> TaskResponse:
    tz_name = _validated_tz(user_timezone)
    task = await service.create_task(
        principal,
        title=payload.title,
        task_type=payload.task_type,
        category=payload.category,
        description=payload.description,
        client_id=payload.client_id,
        meeting_id=payload.meeting_id,
        priority=payload.priority,
        onboarding_stage=payload.onboarding_stage,
        due_at=payload.due_at,
        task_status=payload.task_status,
        last_contacted_at=payload.last_contacted_at,
        now=now,
    )
    return _serialize_task(task, tz_name=tz_name, now=now)


@router.get("/{task_id}", response_model=TaskResponse)
async def get_task(
    task_id: UUID,
    user_timezone: str = Query(default="UTC"),
    principal: AuthPrincipal = Depends(get_current_principal),
    service: TaskService = Depends(get_task_service),
    now: datetime = Depends(get_clock),
) -> TaskResponse:
    tz_name = _validated_tz(user_timezone)
    task = await service.get_task(principal, task_id=task_id)
    return _serialize_task(task, tz_name=tz_name, now=now)


@router.patch("/{task_id}", response_model=TaskResponse)
async def update_task(
    task_id: UUID,
    payload: TaskUpdateRequest,
    user_timezone: str = Query(default="UTC"),
    principal: AuthPrincipal = Depends(get_current_principal),
    service: TaskService = Depends(get_task_service),
    now: datetime = Depends(get_clock),
) -> TaskResponse:
    tz_name = _validated_tz(user_timezone)
    sent = payload.model_fields_set
    task = await service.update_task(
        principal,
        task_id=task_id,
        title=payload.title if "title" in sent else None,
        category=payload.category if "category" in sent else None,
        description=payload.description if "description" in sent else UNSET,
        meeting_id=payload.meeting_id if "meeting_id" in sent else UNSET,
        priority=payload.priority if "priority" in sent else None,
        onboarding_stage=(
            payload.onboarding_stage if "onboarding_stage" in sent else UNSET
        ),
        due_at=payload.due_at if "due_at" in sent else UNSET,
        task_status=payload.task_status if "task_status" in sent else None,
        expected_version=payload.expected_version,
        now=now,
    )
    return _serialize_task(task, tz_name=tz_name, now=now)


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(
    task_id: UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: TaskService = Depends(get_task_service),
    now: datetime = Depends(get_clock),
) -> Response:
    await service.delete_task(principal, task_id=task_id, now=now)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@priority_actions_router.get("", response_model=PriorityActionsListResponse)
async def list_priority_actions(
    limit: int = Query(default=5, ge=1, le=50),
    user_timezone: str | None = Query(default=None),
    principal: AuthPrincipal = Depends(get_current_principal),
    service: TaskService = Depends(get_task_service),
    now: datetime = Depends(get_clock),
) -> PriorityActionsListResponse:
    tz_name = _validated_tz(user_timezone) if user_timezone is not None else None
    actions = await service.list_priority_actions(
        principal, now=now, user_timezone=tz_name
    )
    return PriorityActionsListResponse(
        items=[PriorityActionItemResponse.model_validate(a) for a in actions[:limit]],
        total=len(actions),
    )


@priority_actions_router.get("/suggestions")
async def list_priority_action_suggestions(
    user_timezone: str | None = Query(default=None),
    principal: AuthPrincipal = Depends(get_current_principal),
    service: TaskService = Depends(get_task_service),
    now: datetime = Depends(get_clock),
) -> dict:
    tz_name = _validated_tz(user_timezone) if user_timezone is not None else None
    return await service.get_priority_action_suggestions(
        principal, now=now, user_timezone=tz_name
    )
