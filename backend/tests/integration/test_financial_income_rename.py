from importlib import import_module
from uuid import uuid4

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import settings
from scripts.financial_deletion_worker import propagate_deletions
from scripts.synthetic.generator import generate
from scripts.synthetic.writer import (
    configure_transaction_context,
    insert_synthetic_rows,
)


def upgrade(sync_session):
    context = MigrationContext.configure(sync_session.connection())
    with Operations.context(context):
        import_module(
            "migrations.versions.e83a76c2d541_pluralize_client_incomes"
        ).upgrade()


async def test_income_rename_preserves_rows_constraints_and_rls():
    engine = create_async_engine(
        settings.admin_database_uri.replace("postgresql+psycopg", "postgresql+asyncpg")
    )
    try:
        async with async_sessionmaker(engine)() as session:
            await session.begin()
            try:
                data = generate(
                    7863, organizations=1, advisors_per_org=1, clients_per_advisor=1
                )
                client = data["clients"][0]
                params = {
                    "id": uuid4(),
                    "snapshot_id": uuid4(),
                    "client_id": client["id"],
                    "organization_id": client["organization_id"],
                    "subscription_id": client["subscription_id"],
                }
                await configure_transaction_context(session)
                await insert_synthetic_rows(session, data)
                await session.execute(
                    text("""
                        INSERT INTO client_financial_snapshots
                            (id, client_id, organization_id, subscription_id)
                        VALUES (:snapshot_id, :client_id, :organization_id, :subscription_id)
                    """),
                    params,
                )
                await session.execute(
                    text("""
                        INSERT INTO client_incomes
                            (id, snapshot_id, client_id, organization_id, subscription_id,
                             description, amount, frequency)
                        VALUES (:id, :snapshot_id, :client_id, :organization_id, :subscription_id,
                                'Salary', 123, 'monthly')
                    """),
                    params,
                )
                await session.execute(
                    text("ALTER TABLE client_incomes RENAME TO client_income")
                )
                for kind, old_name in (
                    ("CONSTRAINT", "fk_client_incomes_snapshot"),
                    ("CONSTRAINT", "ck_client_incomes_description_nonblank"),
                    ("CONSTRAINT", "chk_client_incomes_soft_delete"),
                ):
                    await session.execute(
                        text(
                            f"ALTER TABLE client_income RENAME {kind} {old_name} "
                            f"TO {old_name.replace('client_incomes', 'client_income')}"
                        )
                    )
                await session.execute(
                    text(
                        "ALTER INDEX idx_client_incomes_client_id RENAME TO idx_client_income_client_id"
                    )
                )
                await session.run_sync(upgrade)
                assert (
                    await session.scalar(
                        text("SELECT description FROM client_incomes WHERE id = :id"),
                        params,
                    )
                    == "Salary"
                )
                assert (
                    await session.scalar(
                        text("SELECT to_regclass('public.client_income')")
                    )
                    is None
                )
                assert await session.scalar(
                    text(
                        "SELECT to_regclass('public.idx_client_incomes_client_id') IS NOT NULL"
                    )
                )
                assert (
                    await session.scalar(
                        text("""
                        SELECT count(*) FROM pg_constraint
                        WHERE conrelid = 'client_incomes'::regclass
                          AND conname IN ('fk_client_incomes_snapshot',
                              'ck_client_incomes_description_nonblank', 'chk_client_incomes_soft_delete')
                    """)
                    )
                    == 3
                )
                assert await session.scalar(
                    text("""
                        SELECT count(*) = 0 FROM pg_constraint
                        WHERE conrelid = 'client_incomes'::regclass
                          AND strpos(conname, 'client_incomess') > 0
                    """)
                )
                assert await session.scalar(
                    text("""
                        SELECT relrowsecurity AND relforcerowsecurity
                        FROM pg_class WHERE oid = 'client_incomes'::regclass
                    """)
                )
                await session.execute(
                    text(
                        "UPDATE clients SET status = 'deleted', deleted_at = now() WHERE id = :client_id"
                    ),
                    params,
                )
                await propagate_deletions(session)
                assert (
                    await session.scalar(
                        text("SELECT status FROM client_incomes WHERE id = :id"), params
                    )
                    == "deleted"
                )
                await session.run_sync(upgrade)
            finally:
                await session.rollback()
    finally:
        await engine.dispose()


async def test_income_rename_rejects_conflicting_tables():
    engine = create_async_engine(
        settings.admin_database_uri.replace("postgresql+psycopg", "postgresql+asyncpg")
    )
    try:
        async with async_sessionmaker(engine)() as session:
            await session.begin()
            try:
                await session.execute(text("CREATE TABLE client_income (id integer)"))
                with pytest.raises(DBAPIError, match="client_incomes already exists"):
                    async with session.begin_nested():
                        await session.run_sync(upgrade)
            finally:
                await session.rollback()
    finally:
        await engine.dispose()
