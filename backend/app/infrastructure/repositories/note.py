# Below 50% AI-generated code
from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid7

from sqlalchemy import RowMapping, insert, select, update

from app.domain.entities import Note, NoteHistoryEntry
from app.domain.repositories import AbstractNoteRepository
from app.infrastructure.repositories.helpers import (
    BaseSqlAlchemyRepository,
    active_client_join_on,
    subscription_pk_where,
)
from app.infrastructure.tables import clients_table as c
from app.infrastructure.tables import note_history_table as nh
from app.infrastructure.tables import notes_table as n


class SqlAlchemyNoteRepository(BaseSqlAlchemyRepository, AbstractNoteRepository):
    async def get_by_id(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        note_id: UUID,
        *,
        advisor_membership_id: UUID | None = None,
        for_update: bool = False,
    ) -> tuple[Note, UUID | None] | None:
        stmt = (
            select(n, c.c.primary_advisor_membership_id.label("client_advisor_id"))
            .join(c, active_client_join_on(n))
            .where(
                subscription_pk_where(n, organization_id, subscription_id, note_id),
                n.c.deleted_at.is_(None),
            )
        )
        if advisor_membership_id is not None:
            stmt = stmt.where(
                c.c.primary_advisor_membership_id == advisor_membership_id
            )
        if for_update:
            stmt = stmt.with_for_update(of=n)

        row = await self._first(stmt)
        return (
            (self._row_to_entity(row), row["client_advisor_id"])
            if row is not None
            else None
        )

    async def list_by_client(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
        *,
        advisor_membership_id: UUID | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Note]:
        stmt = (
            select(n)
            .join(c, active_client_join_on(n))
            .where(
                n.c.organization_id == organization_id,
                n.c.subscription_id == subscription_id,
                n.c.client_id == client_id,
                n.c.deleted_at.is_(None),
            )
            .order_by(n.c.created_at.desc(), n.c.id.desc())
            .limit(limit)
            .offset(offset)
        )
        if advisor_membership_id is not None:
            stmt = stmt.where(
                c.c.primary_advisor_membership_id == advisor_membership_id
            )
        return [self._row_to_entity(row) for row in await self._all(stmt)]

    async def list_history(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        note_id: UUID,
    ) -> list[NoteHistoryEntry]:
        stmt = (
            select(nh)
            .where(
                nh.c.organization_id == organization_id,
                nh.c.subscription_id == subscription_id,
                nh.c.note_id == note_id,
            )
            .order_by(nh.c.version_number.desc(), nh.c.archived_at.desc())
        )
        return [self._history_row_to_entity(row) for row in await self._all(stmt)]

    @staticmethod
    def _history_row_to_entity(row: RowMapping) -> NoteHistoryEntry:
        return NoteHistoryEntry(
            id=row["id"],
            organization_id=row["organization_id"],
            subscription_id=row["subscription_id"],
            note_id=row["note_id"],
            version_number=int(row["version_number"]),
            title=str(row["title"]),
            content=str(row["content"]),
            edited_by_membership_id=row["edited_by_membership_id"],
            edited_by_agent_id=row["edited_by_agent_id"],
            version_updated_at=row["version_updated_at"],
            archived_at=row["archived_at"],
        )

    async def add(self, note: Note) -> None:
        stmt = (
            insert(n)
            .values(
                id=note.id,
                organization_id=note.organization_id,
                subscription_id=note.subscription_id,
                client_id=note.client_id,
                title=note.title,
                content=note.content,
                author_membership_id=note.author_membership_id,
                author_agent_id=note.author_agent_id,
                version=note.version,
                deleted_at=note.deleted_at,
            )
            .returning(n.c.created_at, n.c.updated_at)
        )
        row = await self._one(stmt)
        note.created_at = row["created_at"]
        note.updated_at = row["updated_at"]

    async def save(self, note: Note) -> None:
        stmt = (
            update(n)
            .where(
                subscription_pk_where(
                    n, note.organization_id, note.subscription_id, note.id
                )
            )
            .values(
                title=note.title,
                content=note.content,
                version=note.version,
                deleted_at=note.deleted_at,
            )
            .returning(n.c.updated_at)
        )
        row = await self._first(stmt)
        if row is not None:
            note.updated_at = row["updated_at"]

    async def archive_version(
        self,
        *,
        organization_id: UUID,
        subscription_id: UUID,
        note_id: UUID,
        version_number: int,
        title: str,
        content: str,
        edited_by_membership_id: UUID | None,
        edited_by_agent_id: UUID | None,
        version_updated_at: datetime,
    ) -> None:
        await self._session.execute(
            insert(nh).values(
                id=uuid7(),
                organization_id=organization_id,
                subscription_id=subscription_id,
                note_id=note_id,
                version_number=version_number,
                title=title,
                content=content,
                edited_by_membership_id=edited_by_membership_id,
                edited_by_agent_id=edited_by_agent_id,
                version_updated_at=version_updated_at,
            )
        )

    @staticmethod
    def _row_to_entity(row: RowMapping) -> Note:
        return Note(
            id=row["id"],
            organization_id=row["organization_id"],
            subscription_id=row["subscription_id"],
            client_id=row["client_id"],
            title=str(row["title"]),
            content=str(row["content"]),
            author_membership_id=row["author_membership_id"],
            author_agent_id=row["author_agent_id"],
            version=int(row["version"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            deleted_at=row["deleted_at"],
        )
