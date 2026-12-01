from importlib import import_module
from uuid import uuid4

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

ITEMS = [
    ("client_expenses", "amount, frequency", "100, 'weekly'"),
    ("client_incomes", "amount, frequency", "100, 'weekly'"),
    ("client_assets", "value", "100"),
    ("client_debts", "balance, interest_rate", "100, 5"),
]


async def setup_item(session, table, columns, values, description):
    data = generate(7860, organizations=1, advisors_per_org=1, clients_per_advisor=1)
    client = data["clients"][0]
    params = {
        "id": uuid4(),
        "snapshot_id": uuid4(),
        "client_id": client["id"],
        "organization_id": client["organization_id"],
        "subscription_id": client["subscription_id"],
        "description": description,
    }
    await configure_transaction_context(session)
    await insert_synthetic_rows(session, data)
    await session.execute(
        text("""
            INSERT INTO client_financial_snapshots
                (id, organization_id, subscription_id, client_id)
            VALUES (:snapshot_id, :organization_id, :subscription_id, :client_id)
        """),
        params,
    )
    insert = text(f"""
        INSERT INTO {table}
            (id, snapshot_id, organization_id, subscription_id, client_id,
             description, {columns})
        VALUES (:id, :snapshot_id, :organization_id, :subscription_id, :client_id,
                :description, {values})
    """)
    await session.execute(insert, params)
    return insert, params


@pytest.mark.parametrize("table,columns,values", ITEMS)
async def test_item_descriptions_reject_whitespace(
    session_factory, table, columns, values
):
    async with session_factory() as session:
        await session.begin()
        try:
            insert, params = await setup_item(
                session, table, columns, values, "  Valid description  "
            )
            for blank in ("", " ", "\t\n\r", "\u00a0", "\u2003\u202f", "\x1c"):
                with pytest.raises(IntegrityError):
                    async with session.begin_nested():
                        await session.execute(
                            insert, {**params, "id": uuid4(), "description": blank}
                        )
                with pytest.raises(IntegrityError):
                    async with session.begin_nested():
                        await session.execute(
                            text(
                                f"UPDATE {table} SET description = :description WHERE id = :id"
                            ),
                            {**params, "description": blank},
                        )
            assert (
                await session.scalar(
                    text(f"SELECT description FROM {table} WHERE id = :id"), params
                )
                == "  Valid description  "
            )
        finally:
            await session.rollback()


@pytest.mark.parametrize("table,columns,values", ITEMS)
async def test_description_migration_requires_existing_rows_to_be_fixed(
    table, columns, values
):
    engine = create_async_engine(
        settings.admin_database_uri.replace("postgresql+psycopg", "postgresql+asyncpg")
    )
    factory = async_sessionmaker(engine)
    try:
        async with factory() as session:
            await session.begin()
            try:
                await session.execute(
                    text(
                        f"ALTER TABLE {table} DROP CONSTRAINT ck_{table}_description_nonblank"
                    )
                )
                _, params = await setup_item(
                    session, table, columns, values, "\t\u00a0"
                )

                def upgrade(sync_session):
                    context = MigrationContext.configure(sync_session.connection())
                    with Operations.context(context):
                        import_module(
                            "migrations.versions.c51f6a9d2b37_nonblank_financial_item_descriptions"
                        ).upgrade()

                with pytest.raises(IntegrityError, match="description_nonblank"):
                    async with session.begin_nested():
                        await session.run_sync(upgrade)
                assert (
                    await session.scalar(
                        text(f"SELECT description FROM {table} WHERE id = :id"), params
                    )
                    == "\t\u00a0"
                )
                await session.execute(
                    text(f"UPDATE {table} SET description = 'Fixed' WHERE id = :id"),
                    params,
                )
                await session.run_sync(upgrade)
                with pytest.raises(IntegrityError):
                    async with session.begin_nested():
                        await session.execute(
                            text(
                                f"UPDATE {table} SET description = ' ' WHERE id = :id"
                            ),
                            params,
                        )
            finally:
                await session.rollback()
    finally:
        await engine.dispose()
