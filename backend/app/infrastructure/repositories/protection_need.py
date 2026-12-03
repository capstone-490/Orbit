# Below 50% Ai-generated code
from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from sqlalchemy import RowMapping, insert, update

from app.domain.entities import ClientProtectionNeed
from app.domain.enums import ProtectionNeedType, RecordStatus
from app.domain.repositories import AbstractProtectionNeedRepository
from app.infrastructure.repositories.helpers import (
    BaseSqlAlchemyRepository,
    active_subscription_select,
    subscription_pk_where,
)
from app.infrastructure.tables import client_protection_needs_table as cpn


class SqlAlchemyProtectionNeedRepository(
    BaseSqlAlchemyRepository, AbstractProtectionNeedRepository
):
    async def list_by_client(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
    ) -> list[ClientProtectionNeed]:
        stmt = (
            active_subscription_select(cpn, organization_id, subscription_id)
            .where(cpn.c.client_id == client_id)
            .order_by(cpn.c.created_at.asc(), cpn.c.id.asc())
        )
        return [self._row_to_entity(row) for row in await self._all(stmt)]

    async def get_by_id(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
        need_id: UUID,
        *,
        for_update: bool = False,
    ) -> ClientProtectionNeed | None:
        stmt = active_subscription_select(cpn, organization_id, subscription_id).where(
            cpn.c.client_id == client_id,
            cpn.c.id == need_id,
        )
        if for_update:
            stmt = stmt.with_for_update()
        row = await self._first(stmt)
        return self._row_to_entity(row) if row is not None else None

    async def add_many(self, needs: list[ClientProtectionNeed]) -> None:
        if not needs:
            return
        stmt = (
            insert(cpn)
            .values(
                [
                    {
                        "id": need.id,
                        "organization_id": need.organization_id,
                        "subscription_id": need.subscription_id,
                        "client_id": need.client_id,
                        "need_type": need.need_type.value,
                        "amount": need.amount,
                        "is_secured": need.is_secured,
                        "status": need.status.value,
                        "deleted_at": need.deleted_at,
                    }
                    for need in needs
                ]
            )
            .returning(cpn.c.id, cpn.c.created_at, cpn.c.updated_at)
        )
        rows_by_id = {row["id"]: row for row in await self._all(stmt)}
        for need in needs:
            row = rows_by_id[need.id]
            need.created_at = row["created_at"]
            need.updated_at = row["updated_at"]

    async def save(self, need: ClientProtectionNeed) -> None:
        stmt = (
            update(cpn)
            .where(
                subscription_pk_where(
                    cpn, need.organization_id, need.subscription_id, need.id
                ),
                cpn.c.client_id == need.client_id,
            )
            .values(
                need_type=need.need_type.value,
                amount=need.amount,
                is_secured=need.is_secured,
                status=need.status.value,
                deleted_at=need.deleted_at,
            )
            .returning(cpn.c.updated_at)
        )
        row = await self._first(stmt)
        if row is not None:
            need.updated_at = row["updated_at"]

    @staticmethod
    def _row_to_entity(row: RowMapping) -> ClientProtectionNeed:
        return ClientProtectionNeed(
            id=row["id"],
            organization_id=row["organization_id"],
            subscription_id=row["subscription_id"],
            client_id=row["client_id"],
            need_type=ProtectionNeedType(str(row["need_type"])),
            amount=Decimal(row["amount"]),
            is_secured=bool(row["is_secured"]),
            status=RecordStatus(str(row["status"])),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            deleted_at=row["deleted_at"],
        )
