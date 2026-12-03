from importlib import import_module
from uuid import uuid4

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import settings
from scripts.financial_deletion_worker import propagate_deletions
from scripts.synthetic.generator import generate
from scripts.synthetic.writer import (
    configure_transaction_context,
    insert_synthetic_rows,
)

ITEMS = {
    "client_expenses": ("amount, frequency", "100, 'weekly'"),
    "client_incomes": ("amount, frequency", "100, 'weekly'"),
    "client_assets": ("value", "100"),
    "client_debts": ("balance, interest_rate", "100, 5"),
}
TABLES = ("client_financial_summaries", "client_financial_snapshots", *ITEMS)


async def insert_records(session):
    data = generate(7861, organizations=2, advisors_per_org=1, clients_per_advisor=2)
    await configure_transaction_context(session)
    await insert_synthetic_rows(session, data)
    records = []
    for client in data["clients"]:
        params = {
            "client_id": client["id"],
            "organization_id": client["organization_id"],
            "subscription_id": client["subscription_id"],
            "snapshot_id": uuid4(),
        }
        await session.execute(
            text("""
                INSERT INTO client_financial_summaries
                    (client_id, organization_id, subscription_id)
                VALUES (:client_id, :organization_id, :subscription_id)
            """),
            params,
        )
        await session.execute(
            text("""
                INSERT INTO client_financial_snapshots
                    (id, client_id, organization_id, subscription_id)
                VALUES (:snapshot_id, :client_id, :organization_id, :subscription_id)
            """),
            params,
        )
        for table, (columns, values) in ITEMS.items():
            await session.execute(
                text(f"""
                    INSERT INTO {table}
                        (id, client_id, organization_id, subscription_id,
                         snapshot_id, description, {columns})
                    VALUES (:id, :client_id, :organization_id, :subscription_id,
                            :snapshot_id, 'Test', {values})
                """),
                {**params, "id": uuid4()},
            )
        records.append(params)
    return records


async def test_worker_marks_descendants_without_deleting_or_restoring(session_factory):
    async with session_factory() as session:
        await session.begin()
        try:
            records = await insert_records(session)
            client_deleted, snapshot_deleted, unaffected = records[:3]
            await session.execute(
                text(
                    "UPDATE clients SET status = 'deleted', deleted_at = now() WHERE id = :client_id"
                ),
                client_deleted,
            )
            await session.execute(
                text("""
                    UPDATE client_financial_snapshots SET status = 'deleted', deleted_at = now()
                    WHERE id = :snapshot_id
                """),
                snapshot_deleted,
            )
            for table in TABLES:
                with pytest.raises(IntegrityError):
                    async with session.begin_nested():
                        await session.execute(
                            text(
                                f"UPDATE {table} SET status = 'deleted' WHERE client_id = :client_id"
                            ),
                            unaffected,
                        )
            with pytest.raises(IntegrityError):
                async with session.begin_nested():
                    await session.execute(
                        text("DELETE FROM clients WHERE id = :client_id"),
                        client_deleted,
                    )

            await propagate_deletions(session)
            await propagate_deletions(session)
            for table in TABLES:
                for params in (client_deleted, snapshot_deleted, unaffected):
                    expected = params is client_deleted or (
                        params is snapshot_deleted
                        and table != "client_financial_summaries"
                    )
                    row = (
                        await session.execute(
                            text(
                                f"SELECT status, deleted_at FROM {table} WHERE client_id = :client_id"
                            ),
                            params,
                        )
                    ).one()
                    assert row.status == ("deleted" if expected else "active")
                    assert (row.deleted_at is not None) == expected

            await session.execute(
                text(
                    "UPDATE clients SET status = 'active', deleted_at = NULL WHERE id = :client_id"
                ),
                client_deleted,
            )
            await propagate_deletions(session)
            for table in TABLES:
                assert (
                    await session.scalar(
                        text(
                            f"SELECT status FROM {table} WHERE client_id = :client_id"
                        ),
                        client_deleted,
                    )
                    == "deleted"
                )
        finally:
            await session.rollback()


async def test_soft_delete_migration_preserves_rows_and_removes_cascades():
    engine = create_async_engine(
        settings.admin_database_uri.replace("postgresql+psycopg", "postgresql+asyncpg")
    )
    try:
        async with async_sessionmaker(engine)() as session:
            await session.begin()
            try:
                records = await insert_records(session)
                for table in TABLES:
                    await session.execute(
                        text(
                            f"ALTER TABLE {table} DROP COLUMN status CASCADE, DROP COLUMN deleted_at CASCADE"
                        )
                    )
                    await session.execute(
                        text(f"""
                            DO $$
                            DECLARE c RECORD;
                            BEGIN
                                FOR c IN SELECT conname, pg_get_constraintdef(oid) AS definition
                                    FROM pg_constraint
                                    WHERE conrelid = '{table}'::regclass AND contype = 'f'
                                LOOP
                                    EXECUTE format('ALTER TABLE {table} DROP CONSTRAINT %I', c.conname);
                                    EXECUTE format('ALTER TABLE {table} ADD CONSTRAINT %I %s ON DELETE CASCADE',
                                                   c.conname, c.definition);
                                END LOOP;
                            END;
                            $$;
                        """)
                    )

                def upgrade(sync_session):
                    context = MigrationContext.configure(sync_session.connection())
                    with Operations.context(context):
                        import_module(
                            "migrations.versions.d28a5b74c916_financial_soft_deletes"
                        ).upgrade()

                await session.run_sync(upgrade)
                for table in TABLES:
                    assert (
                        await session.scalar(
                            text(
                                f"SELECT status FROM {table} WHERE client_id = :client_id"
                            ),
                            records[0],
                        )
                        == "active"
                    )
                    assert (
                        await session.scalar(
                            text("""
                            SELECT count(*) FROM pg_constraint
                            WHERE conrelid = to_regclass(:table)
                              AND contype = 'f' AND confdeltype = 'c'
                        """),
                            {"table": table},
                        )
                        == 0
                    )
            finally:
                await session.rollback()
    finally:
        await engine.dispose()
