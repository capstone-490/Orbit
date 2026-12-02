from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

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
            "organization_id": client["organization_id"],
            "subscription_id": client["subscription_id"],
            "client_id": client["id"],
            "snapshot_id": uuid4(),
        }
        await session.execute(
            text("""
                INSERT INTO client_financial_summaries
                    (organization_id, subscription_id, client_id)
                VALUES (:organization_id, :subscription_id, :client_id)
            """),
            params,
        )
        await session.execute(
            text("""
                INSERT INTO client_financial_snapshots
                    (id, organization_id, subscription_id, client_id)
                VALUES (:snapshot_id, :organization_id, :subscription_id, :client_id)
            """),
            params,
        )
        for table, (columns, values) in ITEMS.items():
            await session.execute(
                text(f"""
                    INSERT INTO {table}
                        (organization_id, subscription_id, client_id,
                         snapshot_id, description, {columns})
                    VALUES (:organization_id, :subscription_id, :client_id,
                            :snapshot_id, 'Test', {values})
                """),
                params,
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
                    UPDATE client_financial_snapshots
                    SET status = 'deleted', deleted_at = now()
                    WHERE id = :snapshot_id
                """),
                snapshot_deleted,
            )

            # Soft-delete check constraint enforces both directions on all 6 tables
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
                            text(
                                f"UPDATE {table} SET deleted_at = now() WHERE client_id = :client_id"
                            ),
                            unaffected,
                        )

            # Hard-deleting a client with financial records is blocked
            with pytest.raises(IntegrityError):
                async with session.begin_nested():
                    await session.execute(
                        text("DELETE FROM clients WHERE id = :client_id"),
                        client_deleted,
                    )

            # Worker propagates soft-deletes idempotently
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

            # Reactivating a client does not auto-restore soft-deleted descendants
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
