# Substantial AI assistance used;
"""Integration tests for scripts.synthetic.writer against a real database.

Most tests run inside a transaction that is rolled back, so they leave the
database unchanged. SET CONSTRAINTS ALL IMMEDIATE makes deferred triggers
(default subscription per organization) run without committing.

Exactly one test commits (via write_synthetic_data) and deletes its rows
afterwards; audit_events rows remain because they are immutable.

Requires ISSUER to be unique to synthetic data: other tests commit
identities with issuer https://auth.example.com.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from scripts.synthetic.fixtures import CLIENT_FIXTURES
from scripts.synthetic.generator import TABLE_ORDER, Row, generate
from scripts.synthetic.writer import (
    AUDIT_ACTOR_ID,
    AUDIT_ACTOR_TYPE,
    SyntheticDataAlreadyPresentError,
    SyntheticSeedFailedError,
    configure_transaction_context,
    has_existing_synthetic_data,
    insert_synthetic_rows,
    write_synthetic_data,
)

SEED = 42
COMMITTED_SEED = (
    4242  # separate IDs (and no fixed clients): committed audit rows are permanent
)
CLIENTS_PER_ADVISOR = 5


@asynccontextmanager
async def rolled_back_transaction(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """Yield a session inside a transaction that is always rolled back."""
    async with session_factory() as session:
        await session.begin()
        try:
            yield session
        finally:
            await session.rollback()


def ids_of(rows: list[Row]) -> list:
    return [row["id"] for row in rows]


async def count_by_ids(session: AsyncSession, table: str, ids: list) -> int:
    # table comes from TABLE_ORDER only.
    return await session.scalar(
        text(f"SELECT count(*) FROM {table} WHERE id = ANY(:ids)"),
        {"ids": ids},
    )


# Rolled-back tests


async def test_inserts_all_rows_and_passes_deferred_trigger(session_factory):
    data = generate(SEED, clients_per_advisor=CLIENTS_PER_ADVISOR)

    async with rolled_back_transaction(session_factory) as session:
        await configure_transaction_context(session)
        counts = await insert_synthetic_rows(session, data)

        # Run deferred triggers now instead of at COMMIT.
        await session.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))

        for table in TABLE_ORDER:
            ids = ids_of(data[table])
            assert await count_by_ids(session, table, ids) == counts[table] == len(ids)


async def test_rls_blocks_inserts_without_bypass(session_factory):
    async with rolled_back_transaction(session_factory) as session:
        # No configure_transaction_context(): identities (no RLS) inserts,
        # organizations (FORCE RLS) must be rejected.
        with pytest.raises(DBAPIError, match="row-level security"):
            await insert_synthetic_rows(session, generate(SEED))


async def test_deferred_trigger_rejects_organization_without_default_subscription(
    session_factory,
):
    data = generate(SEED)
    broken = {
        "identities": data["identities"],
        "organizations": data["organizations"],
    }

    async with rolled_back_transaction(session_factory) as session:
        await configure_transaction_context(session)
        await insert_synthetic_rows(session, broken)

        with pytest.raises(DBAPIError, match="default subscription"):
            await session.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))


async def test_clients_linked_to_advisor_and_default_subscription_in_same_org(
    session_factory,
):
    data = generate(SEED, clients_per_advisor=CLIENTS_PER_ADVISOR)
    client_ids = ids_of(data["clients"])

    async with rolled_back_transaction(session_factory) as session:
        await configure_transaction_context(session)
        await insert_synthetic_rows(session, data)

        # Every client joins to an advisor (membership + profile) and the
        # default subscription, all within the client's own organization.
        linked = await session.scalar(
            text(
                """
                SELECT count(*)
                FROM clients c
                JOIN memberships m
                  ON m.organization_id = c.organization_id
                 AND m.id = c.primary_advisor_membership_id
                JOIN advisor_profiles ap
                  ON ap.organization_id = m.organization_id
                 AND ap.membership_id = m.id
                JOIN subscriptions s
                  ON s.organization_id = c.organization_id
                 AND s.id = c.subscription_id
                 AND s.is_default
                WHERE c.id = ANY(:ids)
                """
            ),
            {"ids": client_ids},
        )
        assert linked == len(client_ids)

        # Each advisor is primary advisor of exactly CLIENTS_PER_ADVISOR clients.
        per_advisor = (
            (
                await session.execute(
                    text(
                        """
                    SELECT count(*)
                    FROM clients
                    WHERE id = ANY(:ids)
                    GROUP BY primary_advisor_membership_id
                    """
                    ),
                    {"ids": client_ids},
                )
            )
            .scalars()
            .all()
        )
        # The first advisor also has the fixed masking-test clients.
        assert len(per_advisor) == len(data["memberships"])
        assert sorted(per_advisor) == sorted(
            [CLIENTS_PER_ADVISOR + len(CLIENT_FIXTURES)]
            + [CLIENTS_PER_ADVISOR] * (len(data["memberships"]) - 1)
        )
        # Every organization's owner is a member of that organization.
        owners_with_membership = await session.scalar(
            text(
                """
                SELECT count(*)
                FROM organizations o
                JOIN memberships m
                  ON m.organization_id = o.id
                 AND m.identity_id = o.owner_identity_id
                WHERE o.id = ANY(:ids)
                """
            ),
            {"ids": ids_of(data["organizations"])},
        )
        assert owners_with_membership == len(data["organizations"])


async def test_audit_events_labelled_with_seed_actor(session_factory):
    data = generate(SEED)
    resource_ids = [str(row["id"]) for rows in data.values() for row in rows]

    async with rolled_back_transaction(session_factory) as session:
        await configure_transaction_context(session)
        await insert_synthetic_rows(session, data)

        rows = (
            await session.execute(
                text(
                    """
                    SELECT resource_type, count(*)
                    FROM audit_events
                    WHERE action_type = 'INSERT'
                      AND actor_type = :actor_type
                      AND actor_id = :actor_id
                      AND resource_id = ANY(:ids)
                    GROUP BY resource_type
                    """
                ),
                {
                    "actor_type": AUDIT_ACTOR_TYPE,
                    "actor_id": AUDIT_ACTOR_ID,
                    "ids": resource_ids,
                },
            )
        ).all()

        assert dict(rows) == {table: len(data[table]) for table in TABLE_ORDER}


async def test_write_synthetic_data_wraps_commit_failure(session_factory):
    data = generate(SEED)
    broken = {
        "identities": data["identities"],
        "organizations": data["organizations"],
    }

    with pytest.raises(SyntheticSeedFailedError, match="default subscription"):
        await write_synthetic_data(session_factory, broken)

    # Nothing was committed, so the seed check still sees an empty database.
    async with rolled_back_transaction(session_factory) as session:
        assert not await has_existing_synthetic_data(session)


# Committed test (cleans up after itself)


async def delete_rows(
    session_factory: async_sessionmaker[AsyncSession],
    data: dict[str, list[Row]],
) -> None:
    """Delete generated rows in reverse foreign-key order and commit."""
    async with session_factory() as session, session.begin():
        await configure_transaction_context(session)
        for table in reversed(TABLE_ORDER):
            await session.execute(
                text(f"DELETE FROM {table} WHERE id = ANY(:ids)"),
                {"ids": ids_of(data[table])},
            )


@pytest.fixture
async def committed_seed_data(session_factory):
    """Generated data for a committed seed; deleted again after the test."""
    async with session_factory() as session:
        already_seeded = await has_existing_synthetic_data(session)
    assert not already_seeded, (
        "Synthetic data already present before the test; "
        "run against a fresh test database (make test-be)."
    )

    data = generate(COMMITTED_SEED, include_fixed_clients=False)
    try:
        yield data
    finally:
        await delete_rows(session_factory, data)


async def test_write_synthetic_data_commits_and_refuses_reseed(
    session_factory, committed_seed_data
):
    data = committed_seed_data

    counts = await write_synthetic_data(session_factory, data)
    assert counts == {table: len(data[table]) for table in TABLE_ORDER}

    # Visible from a new session, so it was committed.
    async with session_factory() as session, session.begin():
        await configure_transaction_context(session)
        for table in TABLE_ORDER:
            ids = ids_of(data[table])
            assert await count_by_ids(session, table, ids) == len(ids)

    with pytest.raises(SyntheticDataAlreadyPresentError):
        await write_synthetic_data(session_factory, data)
