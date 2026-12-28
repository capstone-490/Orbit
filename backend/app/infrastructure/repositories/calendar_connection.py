# 50% or more AI-generated code
from __future__ import annotations

from uuid import UUID

from sqlalchemy import RowMapping, and_, delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.domain.entities import ExternalCalendarConnection
from app.domain.enums import CalendarConnectionStatus, CalendarProvider
from app.domain.repositories import AbstractCalendarConnectionRepository
from app.infrastructure.repositories.helpers import BaseSqlAlchemyRepository
from app.infrastructure.tables import external_calendar_connections_table as ecc


class SqlAlchemyCalendarConnectionRepository(
    BaseSqlAlchemyRepository, AbstractCalendarConnectionRepository
):
    @staticmethod
    def _advisor_provider_where(
        organization_id: UUID, advisor_membership_id: UUID, provider: CalendarProvider
    ):
        return and_(
            ecc.c.organization_id == organization_id,
            ecc.c.advisor_membership_id == advisor_membership_id,
            ecc.c.provider == provider.value,
        )

    async def get_by_advisor(
        self,
        organization_id: UUID,
        advisor_membership_id: UUID,
        provider: CalendarProvider = CalendarProvider.GOOGLE,
    ) -> ExternalCalendarConnection | None:
        stmt = select(ecc).where(
            self._advisor_provider_where(
                organization_id, advisor_membership_id, provider
            )
        )
        row = await self._first(stmt)
        return self._row_to_entity(row) if row is not None else None

    async def upsert(self, connection: ExternalCalendarConnection) -> None:
        stmt = (
            pg_insert(ecc)
            .values(
                id=connection.id,
                organization_id=connection.organization_id,
                advisor_membership_id=connection.advisor_membership_id,
                provider=connection.provider.value,
                credentials_ciphertext=connection.credentials_ciphertext,
                external_calendar_id=connection.external_calendar_id,
                status=connection.status.value,
            )
            .on_conflict_do_update(
                index_elements=[
                    ecc.c.organization_id,
                    ecc.c.advisor_membership_id,
                    ecc.c.provider,
                ],
                set_={
                    "credentials_ciphertext": connection.credentials_ciphertext,
                    "status": connection.status.value,
                },
            )
            .returning(
                ecc.c.id, ecc.c.external_calendar_id, ecc.c.created_at, ecc.c.updated_at
            )
        )
        row = await self._one(stmt)
        connection.id = row["id"]
        connection.external_calendar_id = row["external_calendar_id"]
        connection.created_at = row["created_at"]
        connection.updated_at = row["updated_at"]

    async def update_calendar_id(
        self,
        organization_id: UUID,
        advisor_membership_id: UUID,
        provider: CalendarProvider,
        external_calendar_id: str,
    ) -> None:
        await self._session.execute(
            update(ecc)
            .where(
                self._advisor_provider_where(
                    organization_id, advisor_membership_id, provider
                )
            )
            .values(external_calendar_id=external_calendar_id)
        )

    async def update_status(
        self,
        organization_id: UUID,
        advisor_membership_id: UUID,
        provider: CalendarProvider,
        status: CalendarConnectionStatus,
    ) -> None:
        await self._session.execute(
            update(ecc)
            .where(
                self._advisor_provider_where(
                    organization_id, advisor_membership_id, provider
                )
            )
            .values(status=status.value)
        )

    async def delete_by_advisor(
        self,
        organization_id: UUID,
        advisor_membership_id: UUID,
        provider: CalendarProvider = CalendarProvider.GOOGLE,
    ) -> None:
        await self._session.execute(
            delete(ecc).where(
                self._advisor_provider_where(
                    organization_id, advisor_membership_id, provider
                )
            )
        )

    @staticmethod
    def _row_to_entity(row: RowMapping) -> ExternalCalendarConnection:
        return ExternalCalendarConnection(
            id=row["id"],
            organization_id=row["organization_id"],
            advisor_membership_id=row["advisor_membership_id"],
            provider=CalendarProvider(str(row["provider"])),
            credentials_ciphertext=str(row["credentials_ciphertext"]),
            external_calendar_id=row["external_calendar_id"],
            status=CalendarConnectionStatus(str(row["status"])),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
