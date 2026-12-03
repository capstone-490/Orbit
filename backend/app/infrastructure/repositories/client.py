# 50% or more AI-generated code
from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from uuid import UUID

from sqlalchemy import RowMapping, insert, update
from sqlalchemy.exc import DBAPIError

from app.domain.entities import Client
from app.domain.enums import ClientStatus, OnboardingStage
from app.domain.exceptions import DuplicateClientEmailError
from app.domain.repositories import AbstractClientRepository
from app.infrastructure.repositories.helpers import (
    BaseSqlAlchemyRepository,
    _is_unique_violation,
    active_subscription_select,
    enum_or_none,
    subscription_pk_where,
)
from app.infrastructure.tables import clients_table as c


class SqlAlchemyClientRepository(BaseSqlAlchemyRepository, AbstractClientRepository):
    async def get_by_id(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
        *,
        advisor_membership_id: UUID | None = None,
        for_update: bool = False,
    ) -> Client | None:
        stmt = active_subscription_select(c, organization_id, subscription_id).where(
            c.c.id == client_id
        )
        if advisor_membership_id is not None:
            stmt = stmt.where(
                c.c.primary_advisor_membership_id == advisor_membership_id
            )
        if for_update:
            stmt = stmt.with_for_update()
        row = await self._first(stmt)
        return self._row_to_entity(row) if row is not None else None

    async def list_by_subscription(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        *,
        advisor_membership_id: UUID | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Client]:
        stmt = (
            active_subscription_select(c, organization_id, subscription_id)
            .order_by(c.c.created_at.desc(), c.c.id.desc())
            .limit(limit)
            .offset(offset)
        )
        if advisor_membership_id is not None:
            stmt = stmt.where(
                c.c.primary_advisor_membership_id == advisor_membership_id
            )
        return [self._row_to_entity(row) for row in await self._all(stmt)]

    async def add(self, client: Client) -> None:
        stmt = (
            insert(c)
            .values(
                id=client.id,
                organization_id=client.organization_id,
                subscription_id=client.subscription_id,
                **self._mutable_values(client),
            )
            .returning(c.c.created_at, c.c.updated_at)
        )
        try:
            row = await self._one(stmt)
            client.created_at = row["created_at"]
            client.updated_at = row["updated_at"]
        except DBAPIError as exc:
            if _is_unique_violation(exc, "uq_clients_subscription_email"):
                raise DuplicateClientEmailError(
                    f"An active client with email '{client.email}' already exists in this subscription."
                ) from exc
            raise

    async def save(self, client: Client) -> None:
        stmt = (
            update(c)
            .where(
                subscription_pk_where(
                    c, client.organization_id, client.subscription_id, client.id
                )
            )
            .values(**self._mutable_values(client))
            .returning(c.c.updated_at)
        )
        try:
            row = await self._first(stmt)
            if row is not None:
                client.updated_at = row["updated_at"]
        except DBAPIError as exc:
            if _is_unique_violation(exc, "uq_clients_subscription_email"):
                raise DuplicateClientEmailError(
                    f"An active client with email '{client.email}' already exists in this subscription."
                ) from exc
            raise

    @staticmethod
    def _mutable_values(client: Client) -> dict[str, object]:
        return {
            "display_name": client.display_name,
            "email": client.email,
            "phone": client.phone,
            "address": client.address,
            "date_of_birth": client.date_of_birth,
            "occupation": client.occupation,
            "onboarding_stage": (
                client.onboarding_stage.value
                if client.onboarding_stage is not None
                else None
            ),
            "primary_advisor_membership_id": client.primary_advisor_membership_id,
            "last_contacted_at": client.last_contacted_at,
            "status": client.status.value,
            "deleted_at": client.deleted_at,
        }

    @staticmethod
    def _row_to_entity(row: RowMapping | Mapping[str, Any]) -> Client:
        return Client(
            id=row["id"],
            organization_id=row["organization_id"],
            subscription_id=row["subscription_id"],
            display_name=str(row["display_name"]),
            email=row["email"],
            phone=row["phone"],
            address=row["address"],
            date_of_birth=row["date_of_birth"],
            occupation=row["occupation"],
            onboarding_stage=enum_or_none(OnboardingStage, row["onboarding_stage"]),
            primary_advisor_membership_id=row["primary_advisor_membership_id"],
            last_contacted_at=row["last_contacted_at"],
            status=ClientStatus(str(row["status"])),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            deleted_at=row["deleted_at"],
        )
