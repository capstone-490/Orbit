# No substantial AI-generated code
from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import ExitStack
from typing import Self

import pytest
import pytest_asyncio
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.auth import get_current_advisor
from app.dependencies.deps import get_db
from app.dependencies.uow import get_uow
from app.infrastructure.uow import SqlAlchemyUnitOfWork
from app.main import create_application

pytest_plugins = [
    "tests.fixtures.database",
    "tests.fixtures.auth",
    "tests.fixtures.ai_privacy",
]

DEFAULT_API_VERSION = "v1"


class IsolatedTestUnitOfWork(SqlAlchemyUnitOfWork):
    """
    Resets transaction-local RLS/audit GUCs on every UoW entry inside a shared
    rolled-back test transaction, preventing GUC bleed between HTTP requests
    and guaranteeing unscoped queries fail closed under RLS.
    """

    @property
    def session(self) -> AsyncSession:
        assert self._session is not None, "UnitOfWork session is not active."
        return self._session

    async def __aenter__(self) -> Self:
        await super().__aenter__()
        await self.session.execute(
            text(
                """
                SELECT
                    set_config('app.current_org_id', '', true),
                    set_config('app.bypass_rls', 'off', true),
                    set_config('app.actor_id', '', true),
                    set_config('app.actor_type', 'system', true),
                    set_config('app.effective_subject_id', '', true)
                """
            )
        )
        return self


# v2 Async Fixtures (UoW + JWT Auth + Auto-Rollback)
@pytest.fixture
def uow_factory(
    session_factory: async_sessionmaker[AsyncSession],
) -> Callable[[], IsolatedTestUnitOfWork]:
    return lambda: IsolatedTestUnitOfWork(session_factory)


@pytest.fixture
def app_v2(uow_factory: Callable[[], IsolatedTestUnitOfWork]) -> Iterator[FastAPI]:
    application = create_application()
    application.dependency_overrides[get_uow] = uow_factory
    yield application
    application.dependency_overrides.clear()


@pytest_asyncio.fixture
async def async_client_v2(app_v2: FastAPI) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app_v2)
    async with AsyncClient(
        transport=transport,
        base_url="http://testserver/api/v2",
    ) as ac:
        yield ac


# ============================================================================
@pytest.fixture
def app(db_session):
    application = create_application()
    original_overrides = application.dependency_overrides.copy()

    def override_get_db():
        yield db_session

    def override_get_current_advisor():
        return {"id": 2}

    application.dependency_overrides[get_db] = override_get_db
    application.dependency_overrides[get_current_advisor] = override_get_current_advisor
    yield application

    application.dependency_overrides.clear()
    application.dependency_overrides.update(original_overrides)


@pytest.fixture
def api_client(app):
    """Factory fixture to spawn TestClients for any API version or headers."""
    with ExitStack() as stack:

        def _make_client(version: str = DEFAULT_API_VERSION, **kwargs) -> TestClient:
            return stack.enter_context(
                TestClient(
                    app,
                    base_url=f"http://testserver/api/{version}",
                    **kwargs,
                )
            )

        yield _make_client


@pytest.fixture
def client(api_client, request):
    version = getattr(request, "param", DEFAULT_API_VERSION)
    return api_client(version)


@pytest.fixture
def client_v1(api_client):
    return api_client("v1")


@pytest.fixture
def client_v2(api_client):
    return api_client("v2")
