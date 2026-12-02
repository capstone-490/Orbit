from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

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


@pytest.mark.parametrize("table,columns,values", ITEM_TABLES)
async def test_snapshot_history_and_child_relationship(
    session_factory, table, columns, values
):
    data = generate(7852, organizations=1, advisors_per_org=1, clients_per_advisor=2)
    client = data["clients"][0]
    other_client = data["clients"][1]
    params = {
        "organization_id": client["organization_id"],
        "subscription_id": client["subscription_id"],
        "client_id": client["id"],
    }

    async with session_factory() as session:
        await session.begin()
        try:
            await configure_transaction_context(session)
            await insert_synthetic_rows(session, data)

            insert_snapshot = text("""
                INSERT INTO client_financial_snapshots
                    (organization_id, subscription_id, client_id)
                VALUES (:organization_id, :subscription_id, :client_id)
                RETURNING id
            """)
            snapshot_id = await session.scalar(insert_snapshot, params)
            assert isinstance(snapshot_id, UUID)
            assert snapshot_id.version == 7
            assert snapshot_id != params["client_id"]

            second_snapshot_id = await session.scalar(insert_snapshot, params)
            assert second_snapshot_id != snapshot_id

            other_snapshot_id = await session.scalar(
                insert_snapshot,
                {
                    "organization_id": other_client["organization_id"],
                    "subscription_id": other_client["subscription_id"],
                    "client_id": other_client["id"],
                },
            )

            # Snapshot updated_at trigger fires on update
            previous = await session.scalar(text("SELECT now() - interval '1 day'"))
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

            # Line item defaults to UUIDv7 and links to multiple snapshots
            insert_item = text(f"""
                INSERT INTO {table}
                    (organization_id, subscription_id, client_id, snapshot_id,
                     description, {columns})
                VALUES (:organization_id, :subscription_id, :client_id, :snapshot_id,
                        'Test', {values})
                RETURNING id
            """)
            first_item_id = await session.scalar(
                insert_item, {**params, "snapshot_id": snapshot_id}
            )
            assert isinstance(first_item_id, UUID)
            assert first_item_id.version == 7

            await session.scalar(
                insert_item, {**params, "snapshot_id": second_snapshot_id}
            )

            # Line item updated_at trigger fires on update
            item_updated = await session.scalar(
                text(f"""
                    UPDATE {table}
                    SET description = 'Updated', updated_at = :previous
                    WHERE id = :id
                    RETURNING updated_at
                """),
                {"id": first_item_id, "previous": previous},
            )
            assert item_updated > previous

            # Cross-client or nonexistent snapshot_id is rejected by composite FK
            for invalid_snapshot_id in (other_snapshot_id, uuid4()):
                with pytest.raises(IntegrityError):
                    async with session.begin_nested():
                        await session.execute(
                            insert_item,
                            {**params, "snapshot_id": invalid_snapshot_id},
                        )

            # Hard-deleting a snapshot with child items is blocked (no ON DELETE CASCADE)
            with pytest.raises(IntegrityError):
                async with session.begin_nested():
                    await session.execute(
                        text("DELETE FROM client_financial_snapshots WHERE id = :id"),
                        {"id": snapshot_id},
                    )

            # Audit trigger records line-item mutations
            audit_count = await session.scalar(
                text("""
                    SELECT count(*) FROM audit_events
                    WHERE organization_id = :organization_id
                      AND resource_type = :table
                      AND resource_id = :resource_id
                """),
                {
                    "organization_id": params["organization_id"],
                    "table": table,
                    "resource_id": str(first_item_id),
                },
            )
            assert audit_count >= 2  # INSERT + UPDATE
        finally:
            await session.rollback()


async def test_financial_summary_pk_partial_unique_and_auditing(session_factory):
    data = generate(7855, organizations=1, advisors_per_org=1, clients_per_advisor=1)
    client = data["clients"][0]
    params = {
        "organization_id": client["organization_id"],
        "subscription_id": client["subscription_id"],
        "client_id": client["id"],
    }

    async with session_factory() as session:
        await session.begin()
        try:
            await configure_transaction_context(session)
            await insert_synthetic_rows(session, data)

            insert_summary = text("""
                INSERT INTO client_financial_summaries
                    (organization_id, subscription_id, client_id, risk_tolerance)
                VALUES (:organization_id, :subscription_id, :client_id, 'moderate')
                RETURNING id
            """)
            summary_id = await session.scalar(insert_summary, params)
            assert isinstance(summary_id, UUID)
            assert summary_id.version == 7
            assert summary_id != params["client_id"]

            # Second active summary for the same client is rejected
            with pytest.raises(IntegrityError):
                async with session.begin_nested():
                    await session.execute(insert_summary, params)

            # Soft-deleting allows creating a new active summary
            await session.execute(
                text("""
                    UPDATE client_financial_summaries
                    SET status = 'deleted', deleted_at = now()
                    WHERE id = :id
                """),
                {"id": summary_id},
            )
            new_summary_id = await session.scalar(insert_summary, params)
            assert new_summary_id != summary_id

            # Audit trigger succeeded with UUID resource_id (does not fail NOT NULL)
            audit_count = await session.scalar(
                text("""
                    SELECT count(*) FROM audit_events
                    WHERE organization_id = :organization_id
                      AND resource_type = 'client_financial_summaries'
                      AND resource_id = :resource_id
                """),
                {
                    "organization_id": params["organization_id"],
                    "resource_id": str(summary_id),
                },
            )
            assert audit_count == 2  # INSERT + soft-delete UPDATE
        finally:
            await session.rollback()
