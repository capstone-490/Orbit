from importlib import import_module
from uuid import UUID, uuid4

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import settings
from scripts.synthetic.generator import generate
from scripts.synthetic.writer import (
    configure_transaction_context,
    insert_synthetic_rows,
)


@pytest.mark.parametrize(
    "table,columns,values",
    [
        ("client_expenses", "amount, frequency", "100, 'weekly'"),
        ("client_incomes", "amount, frequency", "100, 'weekly'"),
        ("client_assets", "value", "100"),
        ("client_debts", "balance, interest_rate", "100, 5"),
    ],
)
async def test_snapshot_history_and_child_relationship(
    session_factory, table, columns, values
):
    data = generate(7852, organizations=1, advisors_per_org=1, clients_per_advisor=2)
    client = data["clients"][0]
    other_client = data["clients"][1]
    params = {
        "client_id": client["id"],
        "organization_id": client["organization_id"],
        "subscription_id": client["subscription_id"],
    }

    async with session_factory() as session:
        await session.begin()
        try:
            await configure_transaction_context(session)
            await insert_synthetic_rows(session, data)
            insert = text("""
                INSERT INTO client_financial_snapshots
                    (client_id, organization_id, subscription_id)
                VALUES (:client_id, :organization_id, :subscription_id)
                RETURNING id
            """)
            snapshot_id = await session.scalar(insert, params)
            assert isinstance(snapshot_id, UUID)
            assert snapshot_id.version == 7
            assert snapshot_id != params["client_id"]
            second_snapshot_id = await session.scalar(insert, params)
            assert second_snapshot_id != snapshot_id
            other_snapshot_id = await session.scalar(
                insert,
                {
                    "client_id": other_client["id"],
                    "organization_id": other_client["organization_id"],
                    "subscription_id": other_client["subscription_id"],
                },
            )

            previous = await session.scalar(
                text("SELECT now() - interval '1 day'"),
            )
            updated = await session.scalar(
                text("""
                    UPDATE client_financial_snapshots
                    SET updated_at = :previous
                    WHERE id = :id
                    RETURNING updated_at
                """),
                {"id": snapshot_id, "previous": previous},
            )
            assert updated > previous
            assert updated == await session.scalar(text("SELECT now()"))

            insert_item = text(f"""
                    INSERT INTO {table}
                        (id, client_id, organization_id, subscription_id,
                         snapshot_id, description, {columns})
                    VALUES (:id, :client_id, :organization_id, :subscription_id,
                            :snapshot_id, 'Test', {values})
                """)
            for item_snapshot_id in (snapshot_id, second_snapshot_id):
                await session.execute(
                    insert_item,
                    {**params, "id": uuid4(), "snapshot_id": item_snapshot_id},
                )
            for invalid_snapshot_id in (other_snapshot_id, uuid4()):
                with pytest.raises(IntegrityError):
                    async with session.begin_nested():
                        await session.execute(
                            insert_item,
                            {
                                **params,
                                "id": uuid4(),
                                "snapshot_id": invalid_snapshot_id,
                            },
                        )
            with pytest.raises(IntegrityError):
                async with session.begin_nested():
                    await session.execute(
                        text("DELETE FROM client_financial_snapshots WHERE id = :id"),
                        {"id": snapshot_id},
                    )
            assert (
                await session.scalar(
                    text(f"SELECT count(*) FROM {table} WHERE snapshot_id = :id"),
                    {"id": snapshot_id},
                )
                == 1
            )
            assert (
                await session.scalar(
                    text(f"SELECT count(*) FROM {table} WHERE snapshot_id = :id"),
                    {"id": second_snapshot_id},
                )
                == 1
            )
        finally:
            await session.rollback()


async def test_history_migration_preserves_existing_items():
    engine = create_async_engine(
        settings.admin_database_uri.replace("postgresql+psycopg", "postgresql+asyncpg")
    )
    factory = async_sessionmaker(engine)
    tables = {
        "client_expenses": ("amount, frequency", "100, 'weekly'"),
        "client_incomes": ("amount, frequency", "100, 'weekly'"),
        "client_assets": ("value", "100"),
        "client_debts": ("balance, interest_rate", "100, 5"),
    }
    data = generate(7853, organizations=1, advisors_per_org=1, clients_per_advisor=1)
    client = data["clients"][0]
    params = {
        "client_id": client["id"],
        "organization_id": client["organization_id"],
        "subscription_id": client["subscription_id"],
        "snapshot_id": uuid4(),
    }

    try:
        async with factory() as session:
            await session.begin()
            try:
                await configure_transaction_context(session)
                await insert_synthetic_rows(session, data)
                for table in tables:
                    await session.execute(
                        text(f"ALTER TABLE {table} DROP CONSTRAINT fk_{table}_snapshot")
                    )
                    await session.execute(
                        text(f"ALTER TABLE {table} DROP COLUMN snapshot_id")
                    )
                await session.execute(
                    text("""
                        ALTER TABLE client_financial_snapshots
                        DROP CONSTRAINT uq_snapshots_tenant_client_id,
                        ADD CONSTRAINT old_snapshot_client_unique
                        UNIQUE (organization_id, subscription_id, client_id)
                    """)
                )
                for table in tables:
                    await session.execute(
                        text(f"""
                            ALTER TABLE {table} ADD CONSTRAINT old_{table}_snapshot_fk
                            FOREIGN KEY (organization_id, subscription_id, client_id)
                            REFERENCES client_financial_snapshots
                                (organization_id, subscription_id, client_id)
                            ON DELETE CASCADE
                        """)
                    )
                await session.execute(
                    text("""
                        INSERT INTO client_financial_snapshots
                            (id, organization_id, subscription_id, client_id)
                        VALUES (:snapshot_id, :organization_id, :subscription_id, :client_id)
                    """),
                    params,
                )
                for table, (columns, values) in tables.items():
                    await session.execute(
                        text(f"""
                            INSERT INTO {table}
                                (id, organization_id, subscription_id, client_id,
                                 description, {columns})
                            VALUES (:id, :organization_id, :subscription_id, :client_id,
                                    'Existing item', {values})
                        """),
                        {**params, "id": uuid4()},
                    )

                def upgrade(sync_session):
                    context = MigrationContext.configure(sync_session.connection())
                    with Operations.context(context):
                        import_module(
                            "migrations.versions.b72e9c41d803_snapshot_history"
                        ).upgrade()

                await session.run_sync(upgrade)
                for table in tables:
                    assert (
                        await session.scalar(
                            text(f"""
                                SELECT count(*) FROM {table}
                                WHERE snapshot_id = :snapshot_id
                                  AND description = 'Existing item'
                            """),
                            params,
                        )
                        == 1
                    )
                await session.execute(
                    text("""
                        INSERT INTO client_financial_snapshots
                            (organization_id, subscription_id, client_id)
                        VALUES (:organization_id, :subscription_id, :client_id)
                    """),
                    params,
                )
            finally:
                await session.rollback()
    finally:
        await engine.dispose()
