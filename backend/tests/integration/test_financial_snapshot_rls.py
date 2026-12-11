from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

ITEM_TABLES = [
    ("client_expenses", "amount, frequency", "100, 'weekly'"),
    ("client_incomes", "amount, frequency", "100, 'weekly'"),
    ("client_assets", "value", "100"),
    ("client_debts", "balance, interest_rate", "100, 5"),
]

PARENT_TABLES = [
    (
        "client_financial_summaries",
        """
            INSERT INTO client_financial_summaries
                (organization_id, subscription_id, client_id)
            VALUES (:organization_id, :subscription_id, :client_id)
            RETURNING id
        """,
        "UPDATE client_financial_summaries SET annual_income = 100000 WHERE id = :id",
    ),
    (
        "client_financial_snapshots",
        """
            INSERT INTO client_financial_snapshots (
                organization_id, subscription_id, client_id,
                version_number, created_by_membership_id, status
            )
            VALUES (
                :organization_id, :subscription_id, :client_id,
                :version_number, :membership_id, 'draft'
            )
            RETURNING id
        """,
        "UPDATE client_financial_snapshots SET label = 'Tampered' WHERE id = :id",
    ),
    (
        "client_protection_needs",
        """
            INSERT INTO client_protection_needs (
                organization_id, subscription_id, client_id,
                need_type, amount, is_secured
            )
            VALUES (
                :organization_id, :subscription_id, :client_id,
                'income_replacement', 250000, FALSE
            )
            RETURNING id
        """,
        "UPDATE client_protection_needs SET is_secured = TRUE WHERE id = :id",
    ),
]


async def _seed_tenant(session, name: str) -> dict:
    identity_id = uuid4()
    org_id = uuid4()
    sub_id = uuid4()
    membership_id = uuid4()
    client_id = uuid4()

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
            VALUES (:id, :name, :owner_id, 'active')
        """),
        {"id": org_id, "name": name, "owner_id": identity_id},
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
            VALUES (:id, :org_id, :sub_id, 'Client', 'active')
        """),
        {"id": client_id, "org_id": org_id, "sub_id": sub_id},
    )
    return {
        "organization_id": org_id,
        "subscription_id": sub_id,
        "membership_id": membership_id,
        "client_id": client_id,
    }


async def _seed_two_orgs(session) -> tuple[dict, dict]:
    await session.execute(
        text("""
            SELECT
                set_config('app.bypass_rls', 'on', true),
                set_config('app.actor_type', 'system', true),
                set_config('app.actor_id', 'test-financial-rls', true)
        """)
    )
    tenant_a = await _seed_tenant(session, "Org A")
    tenant_b = await _seed_tenant(session, "Org B")
    return tenant_a, tenant_b


@pytest.mark.parametrize("table,columns,values", ITEM_TABLES)
async def test_financial_items_are_isolated_by_tenant(
    session_factory, table, columns, values
):
    async with session_factory() as session:
        await session.begin()
        try:
            tenant_a, tenant_b = await _seed_two_orgs(session)
            params = {
                **tenant_a,
                "id": uuid4(),
                "snapshot_id": uuid4(),
            }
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
                {"org_id": str(tenant_a["organization_id"])},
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
                {"org_id": str(tenant_b["organization_id"])},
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
    "table,insert_sql,update_sql",
    PARENT_TABLES,
    ids=[t[0] for t in PARENT_TABLES],
)
async def test_financial_parent_tables_are_isolated_by_tenant(
    session_factory, table, insert_sql, update_sql
):
    async with session_factory() as session:
        await session.begin()
        try:
            tenant_a, tenant_b = await _seed_two_orgs(session)
            params = {**tenant_a, "version_number": 1}
            insert = text(insert_sql)
            row_id = await session.scalar(insert, params)

            # Own tenant can read
            await session.execute(
                text("""
                    SELECT set_config('app.bypass_rls', 'off', true),
                           set_config('app.current_org_id', :org_id, true)
                """),
                {"org_id": str(tenant_a["organization_id"])},
            )
            query = text(f"SELECT count(*) FROM {table} WHERE id = :id")
            assert await session.scalar(query, {"id": row_id}) == 1

            # Missing tenant context fails closed
            await session.execute(
                text("SELECT set_config('app.current_org_id', '', true)")
            )
            assert await session.scalar(query, {"id": row_id}) == 0

            # Other tenant cannot read, update, delete, or insert
            await session.execute(
                text("SELECT set_config('app.current_org_id', :org_id, true)"),
                {"org_id": str(tenant_b["organization_id"])},
            )
            assert await session.scalar(query, {"id": row_id}) == 0

            result = await session.execute(text(update_sql), {"id": row_id})
            assert result.rowcount == 0

            result = await session.execute(
                text(f"DELETE FROM {table} WHERE id = :id"), {"id": row_id}
            )
            assert result.rowcount == 0

            with pytest.raises(DBAPIError, match="row-level security"):
                async with session.begin_nested():
                    await session.execute(insert, {**params, "version_number": 2})
        finally:
            await session.rollback()
