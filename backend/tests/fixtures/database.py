# Below 50% AI-generated code
from __future__ import annotations

from collections.abc import AsyncIterator, Iterator

import pytest
import pytest_asyncio
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.infrastructure.database import ensure_asyncpg_uri


@pytest_asyncio.fixture(scope="function")
async def async_db_engine() -> AsyncIterator[AsyncEngine]:
    """
    Uses settings.sqlalchemy_database_uri (orbit_app / orbit_test, NOBYPASSRLS)
    so RLS policies and bypass_rls GUCs are enforced in tests.
    NullPool avoids cross-event-loop connection reuse under pytest-asyncio.
    """
    engine = create_async_engine(
        ensure_asyncpg_uri(settings.sqlalchemy_database_uri),
        poolclass=NullPool,
    )
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def async_db_connection(
    async_db_engine: AsyncEngine,
) -> AsyncIterator[AsyncConnection]:
    """Wraps each async test in an outer transaction that always rolls back."""
    async with async_db_engine.connect() as conn:
        outer_tx = await conn.begin()
        try:
            yield conn
        finally:
            await outer_tx.rollback()


@pytest_asyncio.fixture(scope="function")
async def session_factory(
    async_db_connection: AsyncConnection,
) -> async_sessionmaker[AsyncSession]:
    """
    Async session factory bound to the test's rolled-back outer transaction.
    App commits release SAVEPOINTs so writes remain visible across multiple
    HTTP requests in the same test, then disappear cleanly on teardown.
    """
    return async_sessionmaker(
        bind=async_db_connection,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
        join_transaction_mode="create_savepoint",
    )


@pytest.fixture(scope="session")
def db_engine():
    engine = create_engine(
        settings.sqlalchemy_database_uri,
        pool_pre_ping=True,
    )
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(db_engine) -> Iterator[Session]:
    connection = db_engine.connect()
    transaction = connection.begin()

    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
    )

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()
