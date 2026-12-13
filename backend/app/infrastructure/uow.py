# No Substantial Ai-generated code
from __future__ import annotations

from types import TracebackType
from typing import Self
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.uow import AbstractUnitOfWork
from app.infrastructure.repositories.advisor import SqlAlchemyAdvisorRepository
from app.infrastructure.repositories.booking import SqlAlchemyBookingRepository
from app.infrastructure.repositories.calendar_connection import (
    SqlAlchemyCalendarConnectionRepository,
)
from app.infrastructure.repositories.client import SqlAlchemyClientRepository
from app.infrastructure.repositories.client_presentation import (
    SqlAlchemyClientPresentationRepository,
)
from app.infrastructure.repositories.feature_flag import SqlAlchemyFeatureFlagRepository
from app.infrastructure.repositories.financial import SqlAlchemyFinancialRepository
from app.infrastructure.repositories.goals import SqlAlchemyGoalRepository
from app.infrastructure.repositories.identity import SqlAlchemyIdentityRepository
from app.infrastructure.repositories.meeting import SqlAlchemyMeetingRepository
from app.infrastructure.repositories.note import SqlAlchemyNoteRepository
from app.infrastructure.repositories.outbox import SqlAlchemyOutboxRepository
from app.infrastructure.repositories.protection_need import (
    SqlAlchemyProtectionNeedRepository,
)
from app.infrastructure.repositories.schedule import SqlAlchemyScheduleRepository
from app.infrastructure.repositories.task import SqlAlchemyTaskRepository


class SqlAlchemyUnitOfWork(AbstractUnitOfWork):
    """
    Used to share a session among multiple repositories and control lifecycle of a transaction for multiple queries in sequence.
    """

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        """
        Prepares session. factory knows how to create db sessions, and we store it.
        """
        self._session_factory = session_factory
        self._session: AsyncSession | None = None

    def _require_session(self) -> AsyncSession:
        if self._session is None:
            raise RuntimeError("UnitOfWork session is not active.")
        return self._session

    async def __aenter__(self) -> Self:
        """
        Open a session and provides workers access to this session.
        """
        if self._session is not None:
            raise RuntimeError("UnitOfWork is already active.")
        self._session = self._session_factory()
        self.identities = SqlAlchemyIdentityRepository(self._session)
        self.advisors = SqlAlchemyAdvisorRepository(self._session)
        self.calendar_connections = SqlAlchemyCalendarConnectionRepository(
            self._session
        )
        self.schedules = SqlAlchemyScheduleRepository(self._session)
        self.bookings = SqlAlchemyBookingRepository(self._session)
        self.clients = SqlAlchemyClientRepository(self._session)
        self.client_presentations = SqlAlchemyClientPresentationRepository(
            self._session
        )
        self.feature_flags = SqlAlchemyFeatureFlagRepository(self._session)
        self.meetings = SqlAlchemyMeetingRepository(self._session)
        self.notes = SqlAlchemyNoteRepository(self._session)
        self.outbox = SqlAlchemyOutboxRepository(self._session)
        self.tasks = SqlAlchemyTaskRepository(self._session)
        self.financials = SqlAlchemyFinancialRepository(self._session)
        self.protection_needs = SqlAlchemyProtectionNeedRepository(self._session)
        self.goals = SqlAlchemyGoalRepository(self._session)

        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        try:
            await super().__aexit__(exc_type, exc_val, exc_tb)
        finally:
            if self._session is not None:
                await self._session.close()
                self._session = None

    async def set_tenant_context(
        self,
        organization_id: UUID | None,
        *,
        bypass_rls: bool = False,
        actor_id: UUID | str | None = None,
        actor_type: str = "system",
        effective_subject_id: UUID | str | None = None,
    ) -> None:
        """
        Sets transaction psql session (is_local = true)
        used by RLS functions current_tenant_org_id() and is_rls_bypassed().
        """

        # tell db which orgs info we are allowed to see
        # only lasts for the duration of this transaction
        session = self._require_session()
        await session.execute(
            select(
                func.set_config(
                    "app.current_org_id",
                    str(organization_id) if organization_id is not None else "",
                    True,
                ),
                func.set_config("app.bypass_rls", "on" if bypass_rls else "off", True),
                func.set_config(
                    "app.actor_id",
                    str(actor_id) if actor_id is not None else "",
                    True,
                ),
                func.set_config("app.actor_type", actor_type, True),
                func.set_config(
                    "app.effective_subject_id",
                    str(effective_subject_id)
                    if effective_subject_id is not None
                    else "",
                    True,
                ),
            )
        )

    async def commit(self) -> None:
        if self._session is None:
            raise RuntimeError("UnitOfWork session is not active.")
        await self._session.commit()

    async def rollback(self) -> None:
        if self._session is None:
            raise RuntimeError("UnitOfWork session is not active.")
        await self._session.rollback()
