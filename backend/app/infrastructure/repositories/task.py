# 50% or more AI-generated code
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import RowMapping, func, insert, select, update

from app.domain.entities import Task
from app.domain.enums import (
    OnboardingStage,
    TaskCategory,
    TaskPriority,
    TaskStatus,
    TaskType,
)
from app.domain.exceptions import ConcurrencyConflictError
from app.domain.repositories import AbstractTaskRepository
from app.domain.structs import PriorityActionCandidate, TaskListItem
from app.infrastructure.repositories.helpers import (
    BaseSqlAlchemyRepository,
    active_client_join_on,
    active_subscription_select,
    enum_or_none,
    subscription_pk_where,
)
from app.infrastructure.tables import clients_table as c
from app.infrastructure.tables import tasks_table as t


class SqlAlchemyTaskRepository(BaseSqlAlchemyRepository, AbstractTaskRepository):
    async def get_by_id(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        task_id: UUID,
        *,
        advisor_membership_id: UUID | None = None,
        for_update: bool = False,
    ) -> Task | None:
        stmt = active_subscription_select(t, organization_id, subscription_id).where(
            t.c.id == task_id
        )
        if advisor_membership_id is not None:
            stmt = stmt.where(t.c.advisor_membership_id == advisor_membership_id)
        if for_update:
            stmt = stmt.with_for_update()
        row = await self._first(stmt)
        return self._row_to_entity(row) if row is not None else None

    async def list_for_advisor(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        advisor_membership_id: UUID,
        *,
        client_id: UUID | None = None,
        task_type: TaskType | None = None,
        category: TaskCategory | None = None,
        task_status: TaskStatus | None = None,
        priority: TaskPriority | None = None,
        limit: int = 50,
        offset: int = 0,
        newest_first: bool = False,
    ) -> list[TaskListItem]:
        stmt = (
            select(
                t,
                c.c.display_name.label("client_display_name"),
                c.c.last_contacted_at.label("client_last_contacted_at"),
            )
            .outerjoin(c, active_client_join_on(t))
            .where(
                t.c.organization_id == organization_id,
                t.c.subscription_id == subscription_id,
                t.c.advisor_membership_id == advisor_membership_id,
                t.c.deleted_at.is_(None),
            )
            .limit(limit)
            .offset(offset)
        )
        if newest_first:
            # same date the timeline shows for a task
            occurred = func.coalesce(t.c.completed_at, t.c.created_at)
            stmt = stmt.order_by(occurred.desc().nullslast(), t.c.id.desc())
        else:
            stmt = stmt.order_by(t.c.due_at.asc().nullslast(), t.c.id.asc())
        if client_id is not None:
            stmt = stmt.where(t.c.client_id == client_id)
        if task_type is not None:
            stmt = stmt.where(t.c.task_type == task_type.value)
        if category is not None:
            stmt = stmt.where(t.c.category == category.value)
        if task_status is not None:
            stmt = stmt.where(t.c.task_status == task_status.value)
        if priority is not None:
            stmt = stmt.where(t.c.priority == priority.value)

        return [
            TaskListItem(
                task=self._row_to_entity(row),
                client_display_name=row["client_display_name"],
                client_last_contacted_at=row["client_last_contacted_at"],
            )
            for row in await self._all(stmt)
        ]

    async def list_for_meeting(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        advisor_membership_id: UUID,
        meeting_id: UUID,
    ) -> list[Task]:
        stmt = (
            active_subscription_select(t, organization_id, subscription_id)
            .where(
                t.c.advisor_membership_id == advisor_membership_id,
                t.c.meeting_id == meeting_id,
                t.c.deleted_at.is_(None),
            )
            .order_by(t.c.due_at.asc().nullslast(), t.c.id.asc())
        )
        return [self._row_to_entity(row) for row in await self._all(stmt)]

    async def clear_meeting_link(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        advisor_membership_id: UUID,
        meeting_id: UUID,
    ) -> None:
        stmt = (
            update(t)
            .where(
                t.c.organization_id == organization_id,
                t.c.subscription_id == subscription_id,
                t.c.advisor_membership_id == advisor_membership_id,
                t.c.meeting_id == meeting_id,
                t.c.deleted_at.is_(None),
            )
            .values(meeting_id=None)
        )
        await self._session.execute(stmt)

    async def list_priority_action_candidates(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        advisor_membership_id: UUID,
        *,
        due_before_or_at: datetime,
        active_statuses: tuple[TaskStatus, ...],
        task_type: TaskType | None = TaskType.FOLLOW_UP,
    ) -> list[PriorityActionCandidate]:
        stmt = (
            select(
                t.c.id.label("task_id"),
                t.c.client_id,
                c.c.display_name.label("client_name"),
                c.c.email.label("client_email"),
                c.c.phone.label("client_phone_number"),
                c.c.address.label("client_address"),
                c.c.occupation.label("client_occupation"),
                t.c.title,
                t.c.onboarding_stage,
                t.c.due_at,
                t.c.priority,
                t.c.task_status,
            )
            .join(
                c,
                active_client_join_on(t)
                & (c.c.primary_advisor_membership_id == advisor_membership_id),
            )
            .where(
                t.c.organization_id == organization_id,
                t.c.subscription_id == subscription_id,
                t.c.advisor_membership_id == advisor_membership_id,
                t.c.deleted_at.is_(None),
                t.c.due_at.is_not(None),
                t.c.due_at <= due_before_or_at,
                t.c.task_status.in_([s.value for s in active_statuses]),
            )
        )
        if task_type is not None:
            stmt = stmt.where(t.c.task_type == task_type.value)

        return [
            PriorityActionCandidate(
                task_id=row["task_id"],
                client_id=row["client_id"],
                client_name=str(row["client_name"]),
                client_email=row["client_email"],
                client_phone_number=row["client_phone_number"],
                client_address=row["client_address"],
                client_occupation=row["client_occupation"],
                title=str(row["title"]),
                onboarding_stage=enum_or_none(OnboardingStage, row["onboarding_stage"]),
                due_at=row["due_at"],
                priority=TaskPriority(str(row["priority"])),
                task_status=TaskStatus(str(row["task_status"])),
            )
            for row in await self._all(stmt)
        ]

    async def add(self, task: Task) -> None:
        stmt = (
            insert(t)
            .values(
                id=task.id,
                organization_id=task.organization_id,
                subscription_id=task.subscription_id,
                advisor_membership_id=task.advisor_membership_id,
                folder_id=task.folder_id,
                client_id=task.client_id,
                meeting_id=task.meeting_id,
                assignee_membership_id=task.assignee_membership_id,
                assignee_agent_id=task.assignee_agent_id,
                assigned_at=task.assigned_at,
                last_error=task.last_error,
                version=task.version,
                **self._mutable_values(task),
            )
            .returning(t.c.created_at, t.c.updated_at)
        )
        row = await self._one(stmt)
        task.created_at = row["created_at"]
        task.updated_at = row["updated_at"]

    async def save(self, task: Task, *, expected_version: int) -> None:
        next_version = expected_version + 1
        stmt = (
            update(t)
            .where(
                subscription_pk_where(
                    t, task.organization_id, task.subscription_id, task.id
                ),
                t.c.version == expected_version,
            )
            .values(version=next_version, **self._mutable_values(task))
            .returning(t.c.updated_at)
        )
        row = await self._first(stmt)
        if row is None:
            raise ConcurrencyConflictError(
                "Task was modified concurrently; reload and retry."
            )
        task.version = next_version
        task.updated_at = row["updated_at"]

    @staticmethod
    def _mutable_values(task: Task) -> dict[str, object]:
        return {
            "meeting_id": task.meeting_id,
            "task_type": task.task_type.value,
            "category": task.category.value,
            "title": task.title,
            "description": task.description,
            "priority": task.priority.value,
            "onboarding_stage": (
                task.onboarding_stage.value
                if task.onboarding_stage is not None
                else None
            ),
            "due_at": task.due_at,
            "completed_at": task.completed_at,
            "task_status": task.task_status.value,
            "deleted_at": task.deleted_at,
        }

    @staticmethod
    def _row_to_entity(row: RowMapping) -> Task:
        return Task(
            id=row["id"],
            organization_id=row["organization_id"],
            subscription_id=row["subscription_id"],
            advisor_membership_id=row["advisor_membership_id"],
            folder_id=row["folder_id"],
            client_id=row["client_id"],
            meeting_id=row["meeting_id"],
            task_type=TaskType(str(row["task_type"])),
            category=TaskCategory(str(row["category"])),
            title=str(row["title"]),
            description=row["description"],
            priority=TaskPriority(str(row["priority"])),
            onboarding_stage=enum_or_none(OnboardingStage, row["onboarding_stage"]),
            due_at=row["due_at"],
            assignee_membership_id=row["assignee_membership_id"],
            assignee_agent_id=row["assignee_agent_id"],
            assigned_at=row["assigned_at"],
            completed_at=row["completed_at"],
            last_error=row["last_error"],
            task_status=TaskStatus(str(row["task_status"])),
            version=int(row["version"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            deleted_at=row["deleted_at"],
        )
