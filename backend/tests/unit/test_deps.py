# 50% or more AI-generated code
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid7

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.uow import SqlAlchemyUnitOfWork


class TestSqlAlchemyUnitOfWork:
    @pytest.mark.asyncio
    async def test_sets_tenant_rls_context_and_closes_session(self) -> None:
        session = MagicMock(spec=AsyncSession)
        session.execute = AsyncMock()
        session.rollback = AsyncMock()
        session.close = AsyncMock()
        session_factory = MagicMock(return_value=session)

        org_id = uuid7()
        mem_id = uuid7()

        async with SqlAlchemyUnitOfWork(session_factory) as uow:
            await uow.set_tenant_context(
                org_id, actor_id=mem_id, actor_type="membership"
            )

        session.execute.assert_awaited_once()
        sql = str(session.execute.call_args.args[0])
        assert "set_config" in sql
        session.close.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_session_rolls_back_and_closes_when_consumer_raises(self) -> None:
        session = MagicMock(spec=AsyncSession)
        session.execute = AsyncMock()
        session.rollback = AsyncMock()
        session.close = AsyncMock()
        session_factory = MagicMock(return_value=session)

        with pytest.raises(RuntimeError, match="consumer failed"):
            async with SqlAlchemyUnitOfWork(session_factory):
                raise RuntimeError("consumer failed")

        session.rollback.assert_awaited_once()
        session.close.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_session_closes_when_rls_setup_fails(self) -> None:
        session = MagicMock(spec=AsyncSession)
        session.execute = AsyncMock(side_effect=RuntimeError("database unavailable"))
        session.rollback = AsyncMock()
        session.close = AsyncMock()
        session_factory = MagicMock(return_value=session)

        with pytest.raises(RuntimeError, match="database unavailable"):
            async with SqlAlchemyUnitOfWork(session_factory) as uow:
                await uow.set_tenant_context(uuid7())

        session.close.assert_awaited_once()
