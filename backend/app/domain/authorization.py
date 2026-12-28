# Below 50% Ai-generated code
from __future__ import annotations

from abc import ABC, abstractmethod
from uuid import UUID

from app.domain.entities import Client, Meeting, Note, Task
from app.domain.exceptions import (
    ClientNotFoundError,
    MeetingNotFoundError,
    NoteNotFoundError,
    TaskNotFoundError,
)


class AbstractAuthorizer(ABC):
    """
    Authorization seam between services and the policy engine.
    Phase 1 uses PrimaryAdvisorAuthorizer ; concealing cross-advisor access as 404
    Phase 2 swap in OpenFGAAuthorizer
    """

    @abstractmethod
    async def require_client_access(
        self,
        *,
        actor_membership_id: UUID,
        organization_id: UUID,
        client: Client | None,
        relation: str,
    ) -> Client:
        raise NotImplementedError

    @abstractmethod
    async def require_note_access(
        self,
        *,
        actor_membership_id: UUID,
        organization_id: UUID,
        note: Note | None,
        client_advisor_membership_id: UUID | None,
        relation: str,
    ) -> Note:
        raise NotImplementedError

    @abstractmethod
    async def require_meeting_access(
        self,
        *,
        actor_membership_id: UUID,
        organization_id: UUID,
        meeting: Meeting | None,
        relation: str,
    ) -> Meeting:
        raise NotImplementedError

    @abstractmethod
    async def require_task_access(
        self,
        *,
        actor_membership_id: UUID,
        organization_id: UUID,
        task: Task | None,
        relation: str,
    ) -> Task:
        raise NotImplementedError


class PrimaryAdvisorAuthorizer(AbstractAuthorizer):
    """
    Phase 1 advisor isolation: an advisor may only access clients where
    primary_advisor_membership_id == actor_membership_id. foreign clients returns 404
    """

    async def require_client_access(
        self,
        *,
        actor_membership_id: UUID,
        organization_id: UUID,
        client: Client | None,
        relation: str,
    ) -> Client:
        if (
            client is None
            or client.organization_id != organization_id
            or client.primary_advisor_membership_id != actor_membership_id
        ):
            raise ClientNotFoundError("Client not found.")
        return client

    async def require_note_access(
        self,
        *,
        actor_membership_id: UUID,
        organization_id: UUID,
        note: Note | None,
        client_advisor_membership_id: UUID | None,
        relation: str,
    ) -> Note:
        if (
            note is None
            or note.organization_id != organization_id
            or client_advisor_membership_id != actor_membership_id
        ):
            raise NoteNotFoundError("Note not found.")
        return note

    async def require_meeting_access(
        self,
        *,
        actor_membership_id: UUID,
        organization_id: UUID,
        meeting: Meeting | None,
        relation: str,
    ) -> Meeting:
        if (
            meeting is None
            or meeting.organization_id != organization_id
            or meeting.advisor_membership_id != actor_membership_id
        ):
            raise MeetingNotFoundError("Meeting not found.")
        return meeting

    async def require_task_access(
        self,
        *,
        actor_membership_id: UUID,
        organization_id: UUID,
        task: Task | None,
        relation: str,
    ) -> Task:
        if (
            task is None
            or task.organization_id != organization_id
            or task.advisor_membership_id != actor_membership_id
        ):
            raise TaskNotFoundError("Task not found.")
        return task
