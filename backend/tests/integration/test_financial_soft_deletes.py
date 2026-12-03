from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from scripts.financial_deletion_worker import propagate_deletions

ITEMS = {
    "client_expenses": ("amount, frequency", "100, 'weekly'"),
    "client_incomes": ("amount, frequency", "100, 'weekly'"),
    "client_assets": ("value", "100"),
    "client_debts": ("balance, interest_rate", "100, 5"),
}
CLIENT_SCOPED_ONLY = ("client_financial_summaries", "client_protection_needs")
TABLES = (*CLIENT_SCOPED_ONLY, "client_financial_snapshots", *ITEMS)


async def _seed_client(
    session, *, org_name: str, finalized_snapshot: bool = False
) -> dict:
    identity_id = uuid4()
    org_id = uuid4()
    sub_id = uuid4()
    membership_id = uuid4()
    client_id = uuid4()
    snapshot_id = uuid4()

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
        {"id": org_id, "name": org_name, "owner_id": identity_id},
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

    params = {
        "organization_id": org_id,
        "subscription_id": sub_id,
        "membership_id": membership_id,
        "client_id": client_id,
        "snapshot_id": snapshot_id,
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
            INSERT INTO client_protection_needs (
                organization_id, subscription_id, client_id,
                need_type, amount, is_secured
            )
            VALUES (
                :organization_id, :subscription_id, :client_id,
                'income_replacement', 250000, FALSE
            )
        """),
        params,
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

    if finalized_snapshot:
        await session.execute(
            text("""
                UPDATE client_financial_snapshots
                SET status = 'finalized', finalized_at = now()
                WHERE id = :snapshot_id
            """),
            params,
        )

    return params


async def test_worker_marks_descendants_without_deleting_or_restoring(session_factory):
    async with session_factory() as session:
        await session.begin()
        try:
            await session.execute(
                text("""
                    SELECT
                        set_config('app.bypass_rls', 'on', true),
                        set_config('app.actor_type', 'system', true),
                        set_config('app.actor_id', 'test-soft-deletes', true)
                """)
            )
            client_deleted = await _seed_client(session, org_name="Org Deleted Client")
            snapshot_deleted = await _seed_client(
                session, org_name="Org Deleted Snapshot"
            )
            unaffected = await _seed_client(session, org_name="Org Unaffected")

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

            # Soft-delete check constraint enforces both directions on all 7 tables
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
                live_status = (
                    "draft" if table == "client_financial_snapshots" else "active"
                )
                for params in (client_deleted, snapshot_deleted, unaffected):
                    expected_deleted = params is client_deleted or (
                        params is snapshot_deleted and table not in CLIENT_SCOPED_ONLY
                    )
                    row = (
                        await session.execute(
                            text(
                                f"SELECT status, deleted_at FROM {table} WHERE client_id = :client_id"
                            ),
                            params,
                        )
                    ).one()
                    assert row.status == (
                        "deleted" if expected_deleted else live_status
                    )
                    assert (row.deleted_at is not None) == expected_deleted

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


async def test_worker_soft_deletes_finalized_snapshot_and_items(session_factory):
    async with session_factory() as session:
        await session.begin()
        try:
            await session.execute(
                text("""
                    SELECT
                        set_config('app.bypass_rls', 'on', true),
                        set_config('app.actor_type', 'system', true),
                        set_config('app.actor_id', 'test-soft-deletes-finalized', true)
                """)
            )
            client_finalized = await _seed_client(
                session, org_name="Org Finalized", finalized_snapshot=True
            )

            await session.execute(
                text(
                    "UPDATE clients SET status = 'deleted', deleted_at = now() WHERE id = :client_id"
                ),
                client_finalized,
            )
            await propagate_deletions(session)

            for table in TABLES:
                row = (
                    await session.execute(
                        text(
                            f"SELECT status, deleted_at FROM {table} WHERE client_id = :client_id"
                        ),
                        client_finalized,
                    )
                ).one()
                assert row.status == "deleted"
                assert row.deleted_at is not None
        finally:
            await session.rollback()
