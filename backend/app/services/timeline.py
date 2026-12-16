# 50% or more AI-generated code
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from app.dependencies.authentication import AuthPrincipal
from app.domain.authorization import AbstractAuthorizer, PrimaryAdvisorAuthorizer
from app.domain.enums import TaskType
from app.domain.uow import AbstractUnitOfWork

TimelineKind = Literal["meeting", "note", "follow_up", "task"]
TimelineFilter = Literal["all", "meetings", "notes", "tasks"]

# which kinds each filter chip shows
FILTER_KINDS: dict[str, set[str]] = {
    "all": {"meeting", "note", "follow_up", "task"},
    "meetings": {"meeting"},
    "notes": {"note", "follow_up"},  # "Notes & follow-ups" chip
    "tasks": {"task"},
}


@dataclass(frozen=True, slots=True)
class TimelineItem:
    id: UUID
    kind: TimelineKind
    title: str
    occurred_at: datetime
    status: str | None = None
    summary: str | None = None


class TimelineService:
    def __init__(
        self, uow: AbstractUnitOfWork, authorizer: AbstractAuthorizer | None = None
    ) -> None:
        self._uow = uow
        self._authorizer = authorizer or PrimaryAdvisorAuthorizer()

    async def get_client_timeline(
        self,
        principal: AuthPrincipal,
        *,
        client_id: UUID,
        type_filter: TimelineFilter = "all",
        limit: int = 200,
        now: datetime | None = None,
    ) -> list[TimelineItem]:
        kinds = FILTER_KINDS[type_filter]
        now = now or datetime.now(UTC)
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            client = await uow.clients.get_by_id(
                principal.organization_id,
                principal.subscription_id,
                client_id,
                advisor_membership_id=principal.membership_id,
            )
            # raises ClientNotFoundError -> 404 for another advisor's client
            await self._authorizer.require_client_access(
                actor_membership_id=principal.membership_id,
                organization_id=principal.organization_id,
                client=client,
                relation="can_view",
            )

            items: list[TimelineItem] = []

            if "note" in kinds:
                notes = await uow.notes.list_by_client(
                    principal.organization_id,
                    principal.subscription_id,
                    client_id,
                    advisor_membership_id=principal.membership_id,
                    limit=limit,
                    offset=0,
                )
                items += [
                    TimelineItem(
                        id=n.id,
                        kind="note",
                        title=n.title,
                        occurred_at=n.created_at,
                        summary=n.content,
                        status="ai_agent" if n.author_agent_id else "advisor",
                    )
                    for n in notes
                    if n.created_at
                ]

            if "meeting" in kinds:
                # history only: meetings that have already started, newest first
                meetings = await uow.meetings.list_for_advisor(
                    principal.organization_id,
                    principal.subscription_id,
                    principal.membership_id,
                    client_id=client_id,
                    completion_status=None,
                    start_after=None,
                    end_before=now,
                    limit=limit,
                    offset=0,
                    newest_first=True,
                )
                items += [
                    TimelineItem(
                        id=m.meeting.id,
                        kind="meeting",
                        title=m.meeting.title,
                        occurred_at=m.meeting.scheduled_window.start_at,
                        status=m.meeting.completion_status.value,
                        summary=m.meeting.agenda,
                    )
                    for m in meetings
                ]

            if kinds & {"task", "follow_up"}:
                only_follow_ups = "task" not in kinds
                tasks = await uow.tasks.list_for_advisor(
                    principal.organization_id,
                    principal.subscription_id,
                    principal.membership_id,
                    client_id=client_id,
                    task_type=TaskType.FOLLOW_UP if only_follow_ups else None,
                    category=None,
                    task_status=None,
                    priority=None,
                    limit=limit,
                    offset=0,
                    newest_first=True,
                )
                for row in tasks:
                    t = row.task
                    kind: TimelineKind = (
                        "follow_up" if t.task_type == TaskType.FOLLOW_UP else "task"
                    )
                    when = t.completed_at or t.created_at
                    if kind in kinds and when:
                        items.append(
                            TimelineItem(
                                id=t.id,
                                kind=kind,
                                title=t.title,
                                occurred_at=when,
                                status=t.task_status.value,
                                summary=t.description,
                            )
                        )

        items.sort(key=lambda i: i.occurred_at, reverse=True)  # newest first
        return items[:limit]
