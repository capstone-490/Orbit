# 50% or more AI-generated code
from __future__ import annotations

import asyncio
from datetime import datetime, time, timedelta
from uuid import UUID, uuid7

from app.dependencies.authentication import AuthPrincipal
from app.domain.authorization import AbstractAuthorizer, PrimaryAdvisorAuthorizer
from app.domain.entities import AuthzTupleSpec, Task
from app.domain.enums import (
    MeetingCompletionStatus,
    OnboardingStage,
    TaskCategory,
    TaskPriority,
    TaskStatus,
    TaskType,
)
from app.domain.exceptions import ValidationDomainError
from app.domain.structs import PriorityActionCandidate, TaskListItem
from app.domain.uow import AbstractUnitOfWork
from app.services.ai_suggestions import get_ai_gateway, get_suggestions
from app.services.priority_actions import (
    ACTIVE_STATUSES,
    HIGH_PRIORITY_WINDOW_DAYS,
    RankedPriorityAction,
    rank_priority_actions,
)
from app.services.sla_cal import get_timezone

UNSET = object()


class TaskService:
    def __init__(
        self,
        uow: AbstractUnitOfWork,
        authorizer: AbstractAuthorizer | None = None,
    ) -> None:
        self._uow = uow
        self._authorizer = authorizer or PrimaryAdvisorAuthorizer()

    async def list_tasks(
        self,
        principal: AuthPrincipal,
        *,
        client_id: UUID | None = None,
        task_type: TaskType | None = None,
        category: TaskCategory | None = None,
        task_status: TaskStatus | None = None,
        priority: TaskPriority | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[TaskListItem]:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            if client_id is not None:
                client = await uow.clients.get_by_id(
                    principal.organization_id,
                    principal.subscription_id,
                    client_id,
                    advisor_membership_id=principal.membership_id,
                )
                await self._authorizer.require_client_access(
                    actor_membership_id=principal.membership_id,
                    organization_id=principal.organization_id,
                    client=client,
                    relation="can_view",
                )
            return await uow.tasks.list_for_advisor(
                principal.organization_id,
                principal.subscription_id,
                principal.membership_id,
                client_id=client_id,
                task_type=task_type,
                category=category,
                task_status=task_status,
                priority=priority,
                limit=limit,
                offset=offset,
            )

    async def get_task(self, principal: AuthPrincipal, *, task_id: UUID) -> Task:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            fetched = await uow.tasks.get_by_id(
                principal.organization_id,
                principal.subscription_id,
                task_id,
            )
            return await self._authorizer.require_task_access(
                actor_membership_id=principal.membership_id,
                organization_id=principal.organization_id,
                task=fetched,
                relation="can_view",
            )

    async def create_task(
        self,
        principal: AuthPrincipal,
        *,
        title: str,
        task_type: TaskType = TaskType.GENERAL,
        category: TaskCategory = TaskCategory.PRESENTATIONS,
        description: str | None = None,
        client_id: UUID | None = None,
        meeting_id: UUID | None = None,
        priority: TaskPriority = TaskPriority.MEDIUM,
        onboarding_stage: OnboardingStage | None = None,
        due_at: datetime | None = None,
        task_status: TaskStatus = TaskStatus.TODO,
        last_contacted_at: datetime | None = None,
        now: datetime,
    ) -> Task:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            client = None
            if client_id is not None:
                fetched_client = await uow.clients.get_by_id(
                    principal.organization_id,
                    principal.subscription_id,
                    client_id,
                    advisor_membership_id=principal.membership_id,
                    for_update=last_contacted_at is not None,
                )
                client = await self._authorizer.require_client_access(
                    actor_membership_id=principal.membership_id,
                    organization_id=principal.organization_id,
                    client=fetched_client,
                    relation="can_create",
                )

            if meeting_id is not None:
                fetched_meeting = await uow.meetings.get_by_id(
                    principal.organization_id,
                    principal.subscription_id,
                    meeting_id,
                    advisor_membership_id=principal.membership_id,
                )
                meeting = await self._authorizer.require_meeting_access(
                    actor_membership_id=principal.membership_id,
                    organization_id=principal.organization_id,
                    meeting=fetched_meeting,
                    relation="can_edit",
                )
                self._validate_meeting_link(
                    meeting=meeting,
                    client_id=client_id,
                    now=now,
                )

            task = Task(
                id=uuid7(),
                organization_id=principal.organization_id,
                subscription_id=principal.subscription_id,
                advisor_membership_id=principal.membership_id,
                assignee_membership_id=principal.membership_id,
                assigned_at=now,
                client_id=client_id,
                meeting_id=meeting_id,
                task_type=task_type,
                category=category,
                title=title,
                description=description,
                priority=priority,
                onboarding_stage=onboarding_stage,
                due_at=due_at,
                task_status=task_status,
                completed_at=now if task_status == TaskStatus.COMPLETED else None,
            )
            await uow.tasks.add(task)

            if client is not None and last_contacted_at is not None:
                client.last_contacted_at = last_contacted_at
                await uow.clients.save(client)

            await uow.outbox.enqueue_tuple_upserts(
                organization_id=principal.organization_id,
                aggregate_type="task",
                aggregate_id=task.id,
                tuples=self._task_tuples(task),
            )
            await uow.commit()
            return task

    async def update_task(
        self,
        principal: AuthPrincipal,
        *,
        task_id: UUID,
        title: str | None = None,
        category: TaskCategory | None = None,
        description: str | object = UNSET,
        priority: TaskPriority | None = None,
        onboarding_stage: OnboardingStage | object = UNSET,
        due_at: datetime | object = UNSET,
        meeting_id: UUID | object = UNSET,
        task_status: TaskStatus | None = None,
        expected_version: int | None = None,
        now: datetime,
    ) -> Task:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            fetched = await uow.tasks.get_by_id(
                principal.organization_id,
                principal.subscription_id,
                task_id,
                for_update=True,
            )
            task = await self._authorizer.require_task_access(
                actor_membership_id=principal.membership_id,
                organization_id=principal.organization_id,
                task=fetched,
                relation="can_edit",
            )
            previous_meeting_id = task.meeting_id
            version_to_check = (
                expected_version if expected_version is not None else task.version
            )

            if title is not None:
                task.title = title
            if category is not None:
                task.category = category
            if description is not UNSET:
                task.description = (
                    str(description).strip() if description is not None else None
                )
            if priority is not None:
                task.priority = priority
            if onboarding_stage is not UNSET:
                task.onboarding_stage = onboarding_stage  # type: ignore[assignment]
            if due_at is not UNSET:
                task.due_at = due_at  # type: ignore[assignment]
            if meeting_id is not UNSET:
                if meeting_id is None:
                    task.meeting_id = None
                elif isinstance(meeting_id, UUID):
                    fetched_meeting = await uow.meetings.get_by_id(
                        principal.organization_id,
                        principal.subscription_id,
                        meeting_id,
                        advisor_membership_id=principal.membership_id,
                    )
                    meeting = await self._authorizer.require_meeting_access(
                        actor_membership_id=principal.membership_id,
                        organization_id=principal.organization_id,
                        meeting=fetched_meeting,
                        relation="can_edit",
                    )
                    self._validate_meeting_link(
                        meeting=meeting,
                        client_id=task.client_id,
                        now=now,
                    )
                    task.meeting_id = meeting_id
                else:
                    raise ValidationDomainError("meeting_id must be a UUID or null.")
            if task_status is not None:
                task.transition_status(task_status, now=now)

            task.__post_init__()
            await uow.tasks.save(task, expected_version=version_to_check)
            if previous_meeting_id != task.meeting_id:
                if previous_meeting_id is not None:
                    await uow.outbox.enqueue_tuple_revocations(
                        organization_id=principal.organization_id,
                        aggregate_type="task",
                        aggregate_id=task.id,
                        tuples=[
                            AuthzTupleSpec(
                                user_key=f"meeting:{previous_meeting_id}",
                                relation="meeting",
                                object_key=f"task:{task.id}",
                            )
                        ],
                        aggregate_version=task.version,
                    )
                if task.meeting_id is not None:
                    await uow.outbox.enqueue_tuple_upserts(
                        organization_id=principal.organization_id,
                        aggregate_type="task",
                        aggregate_id=task.id,
                        tuples=[
                            AuthzTupleSpec(
                                user_key=f"meeting:{task.meeting_id}",
                                relation="meeting",
                                object_key=f"task:{task.id}",
                            )
                        ],
                        aggregate_version=task.version,
                    )
            await uow.commit()
            return task

    @staticmethod
    def _validate_meeting_link(
        *,
        meeting,
        client_id: UUID | None,
        now: datetime,
    ) -> None:
        if meeting.client_id is None or meeting.client_id != client_id:
            raise ValidationDomainError(
                "A task can only be linked to a meeting for its client."
            )
        if meeting.completion_status not in (
            MeetingCompletionStatus.SCHEDULED,
            MeetingCompletionStatus.RESCHEDULED,
        ):
            raise ValidationDomainError(
                "A task can only be linked to an upcoming meeting."
            )
        if meeting.scheduled_window.start_at <= now:
            raise ValidationDomainError(
                "A task can only be linked to an upcoming meeting."
            )

    async def delete_task(
        self,
        principal: AuthPrincipal,
        *,
        task_id: UUID,
        now: datetime,
    ) -> None:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            fetched = await uow.tasks.get_by_id(
                principal.organization_id,
                principal.subscription_id,
                task_id,
                for_update=True,
            )
            task = await self._authorizer.require_task_access(
                actor_membership_id=principal.membership_id,
                organization_id=principal.organization_id,
                task=fetched,
                relation="can_delete",
            )
            expected_version = task.version
            task.soft_delete(now=now)
            await uow.tasks.save(task, expected_version=expected_version)
            await uow.outbox.enqueue_tuple_revocations(
                organization_id=principal.organization_id,
                aggregate_type="task",
                aggregate_id=task.id,
                tuples=self._task_tuples(task),
                aggregate_version=task.version,
            )
            await uow.commit()

    async def _load_ranked_priority_actions(
        self,
        principal: AuthPrincipal,
        *,
        now: datetime,
        user_timezone: str | None = None,
    ) -> tuple[list[RankedPriorityAction], dict[UUID, PriorityActionCandidate]]:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            tz_name = user_timezone
            if tz_name is None:
                profile = await uow.advisors.get_by_membership_id(
                    principal.organization_id, principal.membership_id
                )
                tz_name = profile.timezone if profile is not None else "America/Toronto"

            tz = get_timezone(tz_name)
            today = now.astimezone(tz).date()
            # Cover the end of the horizon day in the advisor's timezone
            horizon_end = datetime.combine(
                today + timedelta(days=HIGH_PRIORITY_WINDOW_DAYS + 1),
                time.min,
                tzinfo=tz,
            )
            candidates = await uow.tasks.list_priority_action_candidates(
                principal.organization_id,
                principal.subscription_id,
                principal.membership_id,
                due_before_or_at=horizon_end,
                active_statuses=ACTIVE_STATUSES,
            )

        ranked = rank_priority_actions(candidates, today=today, tz=tz)
        return ranked, {c.task_id: c for c in candidates}

    async def list_priority_actions(
        self,
        principal: AuthPrincipal,
        *,
        now: datetime,
        user_timezone: str | None = None,
    ) -> list[RankedPriorityAction]:
        ranked, _ = await self._load_ranked_priority_actions(
            principal, now=now, user_timezone=user_timezone
        )
        return ranked

    async def get_priority_action_suggestions(
        self,
        principal: AuthPrincipal,
        *,
        now: datetime,
        user_timezone: str | None = None,
    ) -> dict:
        ranked, candidates_by_id = await self._load_ranked_priority_actions(
            principal, now=now, user_timezone=user_timezone
        )
        suggestion_inputs = []
        for action in ranked:
            source = candidates_by_id.get(action.task_id)
            suggestion_inputs.append(
                {
                    "follow_up_id": str(action.task_id),
                    "client_name": action.client_name,
                    "client_email": source.client_email if source else None,
                    "client_phone_number": (
                        source.client_phone_number if source else None
                    ),
                    "client_address": source.client_address if source else None,
                    "client_occupation": source.client_occupation if source else None,
                    "reason": action.title,
                    "financial_planning_stage": (
                        action.onboarding_stage.value
                        if action.onboarding_stage is not None
                        else None
                    ),
                    "priority": action.priority.value,
                    "urgency_reason": action.urgency_reason,
                }
            )
        return await asyncio.to_thread(
            get_suggestions, suggestion_inputs, get_ai_gateway()
        )

    @staticmethod
    def _task_tuples(task: Task) -> list[AuthzTupleSpec]:
        tuples = [
            AuthzTupleSpec(
                user_key=f"subscription:{task.subscription_id}",
                relation="subscription",
                object_key=f"task:{task.id}",
            )
        ]
        if task.client_id is not None:
            tuples.append(
                AuthzTupleSpec(
                    user_key=f"client:{task.client_id}",
                    relation="client",
                    object_key=f"task:{task.id}",
                )
            )
        if task.meeting_id is not None:
            tuples.append(
                AuthzTupleSpec(
                    user_key=f"meeting:{task.meeting_id}",
                    relation="meeting",
                    object_key=f"task:{task.id}",
                )
            )
        if task.advisor_membership_id is not None:
            tuples.append(
                AuthzTupleSpec(
                    user_key=f"membership:{task.advisor_membership_id}",
                    relation="advisor",
                    object_key=f"task:{task.id}",
                )
            )
        if task.assignee_membership_id is not None:
            tuples.append(
                AuthzTupleSpec(
                    user_key=f"membership:{task.assignee_membership_id}",
                    relation="assignee_membership",
                    object_key=f"task:{task.id}",
                )
            )
        return tuples
