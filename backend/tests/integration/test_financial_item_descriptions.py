from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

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

BLANK_STRINGS = ("", " ", "\t\n\r", "\u00a0", "\u2003\u202f", "\x1c")


async def setup_item(session, table, columns, values, description):
    data = generate(7860, organizations=1, advisors_per_org=1, clients_per_advisor=1)
    client = data["clients"][0]
    params = {
        "id": uuid4(),
        "snapshot_id": uuid4(),
        "organization_id": client["organization_id"],
        "subscription_id": client["subscription_id"],
        "client_id": client["id"],
        "description": description,
        "version": 1,
        "creator_member_id": uuid4(),
    }
    await configure_transaction_context(session)
    await insert_synthetic_rows(session, data)
    await session.execute(
        text("""
            INSERT INTO client_financial_snapshots
                (id, organization_id, subscription_id, client_id, version_number, created_by_membership_id)
            VALUES (:snapshot_id, :organization_id, :subscription_id, :client_id, :version_number, :created_by_membership_id)
        """),
        params,
    )
    insert = text(f"""
        INSERT INTO {table}
            (id, organization_id, subscription_id, client_id, snapshot_id,
             description, {columns})
        VALUES (:id, :organization_id, :subscription_id, :client_id, :snapshot_id,
                :description, {values})
    """)
    await session.execute(insert, params)
    return insert, params


@pytest.mark.parametrize("table,columns,values", ITEMS)
async def test_item_descriptions_reject_blank_and_overlong_values(
    session_factory, table, columns, values
):
    async with session_factory() as session:
        await session.begin()
        try:
            insert, params = await setup_item(
                session, table, columns, values, "  Valid description  "
            )

            for invalid in (*BLANK_STRINGS, "x" * 121):
                with pytest.raises(IntegrityError):
                    async with session.begin_nested():
                        await session.execute(
                            insert, {**params, "id": uuid4(), "description": invalid}
                        )
                with pytest.raises(IntegrityError):
                    async with session.begin_nested():
                        await session.execute(
                            text(
                                f"UPDATE {table} SET description = :description WHERE id = :id"
                            ),
                            {**params, "description": invalid},
                        )

            # Exact max length (120 chars) is accepted
            await session.execute(
                insert, {**params, "id": uuid4(), "description": "x" * 120}
            )

            assert (
                await session.scalar(
                    text(f"SELECT description FROM {table} WHERE id = :id"), params
                )
                == "  Valid description  "
            )
        finally:
            await session.rollback()
