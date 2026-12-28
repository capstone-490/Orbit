from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

ITEMS = [
    ("client_expenses", "amount, frequency", "100, 'weekly'"),
    ("client_incomes", "amount, frequency", "100, 'weekly'"),
    ("client_assets", "value", "100"),
    ("client_debts", "balance, interest_rate", "100, 5"),
]

BLANK_STRINGS = ("", " ", "\t\n\r", "\u00a0", "\u2003\u202f", "\x1c")


async def _seed_client_and_draft_snapshot(session) -> dict:
    identity_id = uuid4()
    org_id = uuid4()
    sub_id = uuid4()
    membership_id = uuid4()
    client_id = uuid4()
    snapshot_id = uuid4()

    await session.execute(
        text("""
            SELECT
                set_config('app.bypass_rls', 'on', true),
                set_config('app.actor_type', 'system', true),
                set_config('app.actor_id', 'test-financial-descriptions', true)
        """)
    )
    await session.execute(
        text("""
            INSERT INTO identities (id, issuer, subject, status)
            VALUES (:id, 'local', :subject, 'active')
        """),
        {"id": identity_id, "subject": str(identity_id)},
    )
    await session.execute(
        text("""
            INSERT INTO organizations (id, name, owner_identity_id, status)
            VALUES (:id, 'Test Org', :owner_id, 'active')
        """),
        {"id": org_id, "owner_id": identity_id},
    )
    await session.execute(
        text("""
            INSERT INTO subscriptions (id, organization_id, name, purpose, is_default, status)
            VALUES (:id, :org_id, 'Default', 'default', TRUE, 'active')
        """),
        {"id": sub_id, "org_id": org_id},
    )
    await session.execute(
        text("""
            INSERT INTO memberships (id, organization_id, identity_id, status)
            VALUES (:id, :org_id, :identity_id, 'active')
        """),
        {"id": membership_id, "org_id": org_id, "identity_id": identity_id},
    )
    await session.execute(
        text("""
            INSERT INTO clients (id, organization_id, subscription_id, display_name, status)
            VALUES (:id, :org_id, :sub_id, 'Test Client', 'active')
        """),
        {"id": client_id, "org_id": org_id, "sub_id": sub_id},
    )
    await session.execute(
        text("""
            INSERT INTO client_financial_snapshots (
                id, organization_id, subscription_id, client_id,
                version_number, created_by_membership_id, status
            )
            VALUES (
                :snapshot_id, :organization_id, :subscription_id, :client_id,
                1, :membership_id, 'draft'
            )
        """),
        {
            "snapshot_id": snapshot_id,
            "organization_id": org_id,
            "subscription_id": sub_id,
            "client_id": client_id,
            "membership_id": membership_id,
        },
    )
    return {
        "organization_id": org_id,
        "subscription_id": sub_id,
        "client_id": client_id,
        "snapshot_id": snapshot_id,
    }


async def setup_item(session, table, columns, values, description):
    base = await _seed_client_and_draft_snapshot(session)
    params = {**base, "id": uuid4(), "description": description}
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
