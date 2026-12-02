from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from scripts.synthetic.generator import generate
from scripts.synthetic.writer import (
    configure_transaction_context,
    insert_synthetic_rows,
)

ITEM_TABLES = [
    ("client_expenses", "amount, frequency", "100, 'weekly'"),
    ("client_incomes", "amount, frequency", "100, 'weekly'"),
    ("client_assets", "value", "100"),
    ("client_debts", "balance, interest_rate", "100, 5"),
]


async def _seed_two_orgs(session, seed: int):
    data = generate(seed, organizations=2, advisors_per_org=1, clients_per_advisor=1)
    client = data["clients"][0]
    org_id = client["organization_id"]
    other_org_id = next(
        org["id"] for org in data["organizations"] if org["id"] != org_id
    )
    await configure_transaction_context(session)
    await insert_synthetic_rows(session, data)
    return client, org_id, other_org_id


@pytest.mark.parametrize("table,columns,values", ITEM_TABLES)
async def test_financial_items_are_isolated_by_tenant(
    session_factory, table, columns, values
):
    async with session_factory() as session:
        await session.begin()
        try:
            client, org_id, other_org_id = await _seed_two_orgs(session, 7851)
            params = {
                "id": uuid4(),
                "organization_id": org_id,
                "subscription_id": client["subscription_id"],
                "client_id": client["id"],
                "snapshot_id": uuid4(),
            }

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
                    (id, organization_id, subscription_id, client_id,
                     snapshot_id, description, {columns})
                VALUES (:id, :organization_id, :subscription_id, :client_id,
                        :snapshot_id, 'Test', {values})
            """)
            await session.execute(insert, params)

            # Own tenant can read
            await session.execute(
                text("""
                    SELECT set_config('app.bypass_rls', 'off', true),
                           set_config('app.current_org_id', :org_id, true)
                """),
                {"org_id": str(org_id)},
            )
            query = text(f"SELECT count(*) FROM {table} WHERE id = :id")
            assert await session.scalar(query, params) == 1

            # Missing tenant context fails closed
            await session.execute(
                text("SELECT set_config('app.current_org_id', '', true)")
            )
            assert await session.scalar(query, params) == 0

            # Other tenant cannot read, update, delete, or insert
            await session.execute(
                text("SELECT set_config('app.current_org_id', :org_id, true)"),
                {"org_id": str(other_org_id)},
            )
            assert await session.scalar(query, params) == 0

            result = await session.execute(
                text(f"UPDATE {table} SET description = 'Changed' WHERE id = :id"),
                params,
            )
            assert result.rowcount == 0

            result = await session.execute(
                text(f"DELETE FROM {table} WHERE id = :id"), params
            )
            assert result.rowcount == 0

            with pytest.raises(DBAPIError, match="row-level security"):
                async with session.begin_nested():
                    await session.execute(insert, {**params, "id": uuid4()})
        finally:
            await session.rollback()


@pytest.mark.parametrize(
    "table",
    ["client_financial_summaries", "client_financial_snapshots"],
)
async def test_financial_parent_tables_are_isolated_by_tenant(session_factory, table):
    async with session_factory() as session:
        await session.begin()
        try:
            client, org_id, other_org_id = await _seed_two_orgs(session, 7854)
            params = {
                "organization_id": org_id,
                "subscription_id": client["subscription_id"],
                "client_id": client["id"],
            }
            insert = text(f"""
                INSERT INTO {table} (organization_id, subscription_id, client_id)
                VALUES (:organization_id, :subscription_id, :client_id)
                RETURNING id
            """)
            row_id = await session.scalar(insert, params)

            await session.execute(
                text("""
                    SELECT set_config('app.bypass_rls', 'off', true),
                           set_config('app.current_org_id', :org_id, true)
                """),
                {"org_id": str(org_id)},
            )
            query = text(f"SELECT count(*) FROM {table} WHERE id = :id")
            assert await session.scalar(query, {"id": row_id}) == 1

            await session.execute(
                text("SELECT set_config('app.current_org_id', :org_id, true)"),
                {"org_id": str(other_org_id)},
            )
            assert await session.scalar(query, {"id": row_id}) == 0

            with pytest.raises(DBAPIError, match="row-level security"):
                async with session.begin_nested():
                    await session.execute(insert, params)
        finally:
            await session.rollback()
