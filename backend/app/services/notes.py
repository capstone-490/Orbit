# 50% or more AI-generated code
from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid7

from app.dependencies.authentication import AuthPrincipal
from app.domain.authorization import AbstractAuthorizer, PrimaryAdvisorAuthorizer
from app.domain.entities import AuthzTupleSpec, Note, NoteHistoryEntry
from app.domain.uow import AbstractUnitOfWork


class NoteService:
    def __init__(
        self,
        uow: AbstractUnitOfWork,
        authorizer: AbstractAuthorizer | None = None,
    ) -> None:
        self._uow = uow
        self._authorizer = authorizer or PrimaryAdvisorAuthorizer()

    async def list_client_notes(
        self,
        principal: AuthPrincipal,
        *,
        client_id: UUID,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Note]:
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
            await self._authorizer.require_client_access(
                actor_membership_id=principal.membership_id,
                organization_id=principal.organization_id,
                client=client,
                relation="can_view",
            )
            return await uow.notes.list_by_client(
                principal.organization_id,
                principal.subscription_id,
                client_id,
                advisor_membership_id=principal.membership_id,
                limit=limit,
                offset=offset,
            )

    async def list_note_history(
        self,
        principal: AuthPrincipal,
        *,
        note_id: UUID,
    ) -> list[NoteHistoryEntry]:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            found = await uow.notes.get_by_id(
                principal.organization_id,
                principal.subscription_id,
                note_id,
            )
            note, client_advisor_id = found if found is not None else (None, None)
            await self._authorizer.require_note_access(
                actor_membership_id=principal.membership_id,
                organization_id=principal.organization_id,
                note=note,
                client_advisor_membership_id=client_advisor_id,
                relation="view",
            )
            return await uow.notes.list_history(
                principal.organization_id,
                principal.subscription_id,
                note_id,
            )

    async def get_note(self, principal: AuthPrincipal, *, note_id: UUID) -> Note:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            found = await uow.notes.get_by_id(
                principal.organization_id,
                principal.subscription_id,
                note_id,
            )
            note, client_advisor_id = found if found is not None else (None, None)
            return await self._authorizer.require_note_access(
                actor_membership_id=principal.membership_id,
                organization_id=principal.organization_id,
                note=note,
                client_advisor_membership_id=client_advisor_id,
                relation="can_view",
            )

    async def create_note(
        self,
        principal: AuthPrincipal,
        *,
        client_id: UUID,
        title: str,
        content: str,
    ) -> Note:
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
            await self._authorizer.require_client_access(
                actor_membership_id=principal.membership_id,
                organization_id=principal.organization_id,
                client=client,
                relation="can_create",
            )
            note = Note(
                id=uuid7(),
                organization_id=principal.organization_id,
                subscription_id=principal.subscription_id,
                client_id=client_id,
                title=title,
                content=content,
                author_membership_id=principal.membership_id,
            )
            await uow.notes.add(note)
            await uow.outbox.enqueue_tuple_upserts(
                organization_id=principal.organization_id,
                aggregate_type="note",
                aggregate_id=note.id,
                tuples=self._note_tuples(note),
            )
            await uow.commit()
            return note

    async def update_note(
        self,
        principal: AuthPrincipal,
        *,
        note_id: UUID,
        title: str | None = None,
        content: str | None = None,
        now: datetime | None = None,
    ) -> Note:
        effective_now = now or datetime.now(UTC)
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            found = await uow.notes.get_by_id(
                principal.organization_id,
                principal.subscription_id,
                note_id,
                for_update=True,
            )
            fetched, client_advisor_id = found if found is not None else (None, None)
            note = await self._authorizer.require_note_access(
                actor_membership_id=principal.membership_id,
                organization_id=principal.organization_id,
                note=fetched,
                client_advisor_membership_id=client_advisor_id,
                relation="can_edit",
            )

            prev_version = note.version
            prev_title = note.title
            prev_content = note.content
            prev_updated_at = note.updated_at or note.created_at or effective_now

            if title is not None:
                note.title = title
            if content is not None:
                note.content = content
            note.__post_init__()

            if note.title != prev_title or note.content != prev_content:
                await uow.notes.archive_version(
                    organization_id=note.organization_id,
                    subscription_id=note.subscription_id,
                    note_id=note.id,
                    version_number=prev_version,
                    title=prev_title,
                    content=prev_content,
                    edited_by_membership_id=principal.membership_id,
                    edited_by_agent_id=None,
                    version_updated_at=prev_updated_at,
                )
                note.version = prev_version + 1
                await uow.notes.save(note)
                await uow.commit()
            return note

    async def delete_note(
        self,
        principal: AuthPrincipal,
        *,
        note_id: UUID,
        now: datetime,
    ) -> None:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            found = await uow.notes.get_by_id(
                principal.organization_id,
                principal.subscription_id,
                note_id,
                for_update=True,
            )
            fetched, client_advisor_id = found if found is not None else (None, None)
            note = await self._authorizer.require_note_access(
                actor_membership_id=principal.membership_id,
                organization_id=principal.organization_id,
                note=fetched,
                client_advisor_membership_id=client_advisor_id,
                relation="can_delete",
            )
            note.soft_delete(now=now)
            await uow.notes.save(note)
            await uow.outbox.enqueue_tuple_revocations(
                organization_id=principal.organization_id,
                aggregate_type="note",
                aggregate_id=note.id,
                tuples=self._note_tuples(note),
            )
            await uow.commit()

    @staticmethod
    def _note_tuples(note: Note) -> list[AuthzTupleSpec]:
        tuples = [
            AuthzTupleSpec(
                user_key=f"client:{note.client_id}",
                relation="client",
                object_key=f"note:{note.id}",
            )
        ]
        if note.author_membership_id is not None:
            tuples.append(
                AuthzTupleSpec(
                    user_key=f"membership:{note.author_membership_id}",
                    relation="author_membership",
                    object_key=f"note:{note.id}",
                )
            )
        return tuples
