from __future__ import annotations

from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import RowMapping

from app.domain.entities import ClientPresentation
from app.domain.repositories import AbstractClientPresentationRepository
from app.infrastructure.repositories.helpers import BaseSqlAlchemyRepository
from app.infrastructure.tables import (
    client_presentation_catalog_table as catalog,
)
from app.infrastructure.tables import (
    client_presentation_status_table as statuses,
)


class SqlAlchemyClientPresentationRepository(
    BaseSqlAlchemyRepository, AbstractClientPresentationRepository
):
    async def list_for_client(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
    ) -> list[ClientPresentation]:
        join_condition = and_(
            statuses.c.organization_id == organization_id,
            statuses.c.subscription_id == subscription_id,
            statuses.c.client_id == client_id,
            statuses.c.presentation_id == catalog.c.id,
        )
        stmt = (
            select(
                catalog.c.slug,
                catalog.c.name,
                catalog.c.stage,
                catalog.c.deck_url,
                func.coalesce(statuses.c.status, "not_started").label("status"),
                statuses.c.completed_at,
                statuses.c.updated_at,
            )
            .select_from(catalog.outerjoin(statuses, join_condition))
            .order_by(catalog.c.sort_order)
        )
        return [self._to_entity(row) for row in await self._all(stmt)]

    async def set_status(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
        presentation_slug: str,
        status: str,
    ) -> ClientPresentation | None:
        catalog_row = await self._first(
            select(catalog).where(catalog.c.slug == presentation_slug)
        )
        if catalog_row is None:
            return None

        completed_at = func.now() if status == "completed" else None
        stmt = (
            insert(statuses)
            .values(
                organization_id=organization_id,
                subscription_id=subscription_id,
                client_id=client_id,
                presentation_id=catalog_row["id"],
                status=status,
                completed_at=completed_at,
                updated_at=func.now(),
            )
            .on_conflict_do_update(
                index_elements=[
                    statuses.c.organization_id,
                    statuses.c.subscription_id,
                    statuses.c.client_id,
                    statuses.c.presentation_id,
                ],
                set_={
                    "status": status,
                    "completed_at": completed_at,
                    "updated_at": func.now(),
                },
            )
            .returning(statuses.c.completed_at, statuses.c.updated_at)
        )
        status_row = await self._one(stmt)
        return ClientPresentation(
            slug=str(catalog_row["slug"]),
            name=str(catalog_row["name"]),
            stage=str(catalog_row["stage"]),
            deck_url=catalog_row["deck_url"],
            status=status,
            completed_at=status_row["completed_at"],
            updated_at=status_row["updated_at"],
        )

    @staticmethod
    def _to_entity(row: RowMapping) -> ClientPresentation:
        return ClientPresentation(
            slug=str(row["slug"]),
            name=str(row["name"]),
            stage=str(row["stage"]),
            deck_url=row["deck_url"],
            status=str(row["status"]),
            completed_at=row["completed_at"],
            updated_at=row["updated_at"],
        )
