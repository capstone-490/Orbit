# 50% or more AI-generated code
from __future__ import annotations

from uuid import UUID, uuid7

from sqlalchemy import func, insert, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.domain.entities import AuthzTupleSpec
from app.domain.repositories import AbstractOutboxRepository
from app.infrastructure.repositories.helpers import BaseSqlAlchemyRepository
from app.infrastructure.tables import authorization_projections_table as ap
from app.infrastructure.tables import outbox_events_table as oe


class SqlAlchemyOutboxRepository(BaseSqlAlchemyRepository, AbstractOutboxRepository):
    async def enqueue_tuple_upserts(
        self,
        *,
        organization_id: UUID,
        aggregate_type: str,
        aggregate_id: UUID,
        tuples: list[AuthzTupleSpec],
        aggregate_version: int = 1,
    ) -> None:
        if not tuples:
            return

        # Deduplicate by tuple_key so a single batch upsert never conflicts with itself.
        unique_tuples = list({t.tuple_key: t for t in tuples}.values())
        insert_stmt = pg_insert(ap).values(
            [
                {
                    "id": uuid7(),
                    "organization_id": organization_id,
                    "tuple_key": t.tuple_key,
                    "user_key": t.user_key,
                    "relation": t.relation,
                    "object_key": t.object_key,
                    "condition_name": t.condition_name,
                    "condition_context": t.condition_context,
                    "source_entity_type": aggregate_type,
                    "source_entity_id": aggregate_id,
                    "source_version": aggregate_version,
                    "status": "pending",
                }
                for t in unique_tuples
            ]
        )
        await self._session.execute(
            insert_stmt.on_conflict_do_update(
                index_elements=[
                    ap.c.source_entity_type,
                    ap.c.source_entity_id,
                    ap.c.tuple_key,
                ],
                set_={
                    "condition_name": insert_stmt.excluded.condition_name,
                    "condition_context": insert_stmt.excluded.condition_context,
                    "source_version": insert_stmt.excluded.source_version,
                    "status": "pending",
                    "last_reconciled_at": func.now(),
                },
            )
        )
        await self._insert_event(
            organization_id=organization_id,
            event_type="authz.tuples.upsert",
            aggregate_type=aggregate_type,
            aggregate_id=aggregate_id,
            aggregate_version=aggregate_version,
            payload={"writes": [t.to_payload() for t in unique_tuples]},
        )

    async def enqueue_tuple_revocations(
        self,
        *,
        organization_id: UUID,
        aggregate_type: str,
        aggregate_id: UUID,
        tuples: list[AuthzTupleSpec],
        aggregate_version: int = 1,
    ) -> None:
        if not tuples:
            return

        tuple_keys = [t.tuple_key for t in tuples]
        await self._session.execute(
            update(ap)
            .where(
                ap.c.organization_id == organization_id,
                ap.c.source_entity_type == aggregate_type,
                ap.c.source_entity_id == aggregate_id,
                ap.c.tuple_key.in_(tuple_keys),
            )
            .values(
                status="revoked",
                source_version=aggregate_version,
                last_reconciled_at=func.now(),
            )
        )
        await self._insert_event(
            organization_id=organization_id,
            event_type="authz.tuples.delete",
            aggregate_type=aggregate_type,
            aggregate_id=aggregate_id,
            aggregate_version=aggregate_version,
            payload={"deletes": [t.to_payload() for t in tuples]},
        )

    async def _insert_event(
        self,
        *,
        organization_id: UUID,
        event_type: str,
        aggregate_type: str,
        aggregate_id: UUID,
        aggregate_version: int,
        payload: dict[str, object],
    ) -> None:
        await self._session.execute(
            insert(oe).values(
                id=uuid7(),
                organization_id=organization_id,
                event_type=event_type,
                aggregate_type=aggregate_type,
                aggregate_id=aggregate_id,
                aggregate_version=aggregate_version,
                payload=payload,
                status="pending",
            )
        )
