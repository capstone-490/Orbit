from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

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
async def test_financial_items_are_isolated_by_tenant(
    session_factory, table, columns, values
):
    data = generate(7851, organizations=2, advisors_per_org=1, clients_per_advisor=1)
    client = data["clients"][0]
    client_id = client["id"]
    org_id = client["organization_id"]
    other_org_id = next(
        org["id"] for org in data["organizations"] if org["id"] != org_id
    )
    params = {
        "id": uuid4(),
        "client_id": client_id,
        "organization_id": org_id,
        "subscription_id": client["subscription_id"],
        "snapshot_id": uuid4(),
    }

    async with session_factory() as session:
        await session.begin()
        try:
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
            insert = text(f"""
                INSERT INTO {table}
                    (id, client_id, organization_id, subscription_id,
                     snapshot_id, description, {columns})
                VALUES (:id, :client_id, :organization_id, :subscription_id,
                        :snapshot_id, 'Test', {values})
            """)
            await session.execute(insert, params)
            await session.execute(
                text("""
                    SELECT set_config('app.bypass_rls', 'off', true),
                           set_config('app.current_org_id', :org_id, true)
                """),
                {"org_id": str(org_id)},
            )
            query = text(f"SELECT count(*) FROM {table} WHERE id = :id")
            assert await session.scalar(query, params) == 1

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
            params["id"] = uuid4()
            with pytest.raises(DBAPIError, match="row-level security"):
                await session.execute(insert, params)
        finally:
            await session.rollback()
