from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

ITEM_TABLES = [
    ("client_expenses", "amount, frequency", "100, 'weekly'"),
    ("client_incomes", "amount, frequency", "100, 'weekly'"),
    ("client_assets", "value", "100"),
    ("client_debts", "balance, interest_rate", "100, 5"),
]


async def _seed_org_with_two_clients(session) -> tuple[dict, dict]:
    identity_id = uuid4()
    org_id = uuid4()
    sub_id = uuid4()
    membership_id = uuid4()
    client_1_id = uuid4()
    client_2_id = uuid4()

    await session.execute(
        text("""
            SELECT
                set_config('app.bypass_rls', 'on', true),
                set_config('app.actor_type', 'system', true),
                set_config('app.actor_id', 'test-financial-schema', true)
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
            VALUES (:id, 'Schema Test Org', :owner_id, 'active')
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
    for cid, name in ((client_1_id, "Client 1"), (client_2_id, "Client 2")):
        await session.execute(
            text("""
                INSERT INTO clients (id, organization_id, subscription_id, display_name, status)
                VALUES (:id, :org_id, :sub_id, :name, 'active')
            """),
            {"id": cid, "org_id": org_id, "sub_id": sub_id, "name": name},
        )

    base = {
        "organization_id": org_id,
        "subscription_id": sub_id,
        "membership_id": membership_id,
    }
    return {**base, "client_id": client_1_id}, {**base, "client_id": client_2_id}


@pytest.mark.parametrize("table,columns,values", ITEM_TABLES)
async def test_snapshot_history_and_child_relationship(
    session_factory, table, columns, values
):
    async with session_factory() as session:
        await session.begin()
        try:
            client, other_client = await _seed_org_with_two_clients(session)

            insert_snapshot = text("""
                INSERT INTO client_financial_snapshots (
                    organization_id, subscription_id, client_id,
                    version_number, created_by_membership_id, status
                )
                VALUES (
                    :organization_id, :subscription_id, :client_id,
                    :version_number, :membership_id, 'draft'
                )
                RETURNING id
            """)

            # Create draft v1
            snapshot_id = await session.scalar(
                insert_snapshot, {**client, "version_number": 1}
            )
            assert isinstance(snapshot_id, UUID)
            assert snapshot_id.version == 7
            assert snapshot_id != client["client_id"]

            # Second concurrent draft for the same client is rejected
            with pytest.raises(IntegrityError):
                async with session.begin_nested():
                    await session.execute(
                        insert_snapshot, {**client, "version_number": 2}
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

            # Line item defaults to UUIDv7 and links to draft v1
            insert_item = text(f"""
                INSERT INTO {table}
                    (organization_id, subscription_id, client_id, snapshot_id,
                     description, {columns})
                VALUES (:organization_id, :subscription_id, :client_id, :snapshot_id,
                        'Test', {values})
                RETURNING id
            """)
            first_item_id = await session.scalar(
                insert_item, {**client, "snapshot_id": snapshot_id}
            )
            assert isinstance(first_item_id, UUID)
            assert first_item_id.version == 7

            # Line item updated_at trigger fires on update while draft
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

            # Finalize v1 -> allows creating draft v2 for snapshot history
            await session.execute(
                text("""
                    UPDATE client_financial_snapshots
                    SET status = 'finalized', finalized_at = now()
                    WHERE id = :id
                """),
                {"id": snapshot_id},
            )
            second_snapshot_id = await session.scalar(
                insert_snapshot, {**client, "version_number": 2}
            )
            assert second_snapshot_id != snapshot_id

            # Duplicate version_number is rejected even after v1 is finalized
            with pytest.raises(IntegrityError):
                async with session.begin_nested():
                    await session.execute(
                        text("""
                            INSERT INTO client_financial_snapshots (
                                organization_id, subscription_id, client_id,
                                version_number, created_by_membership_id,
                                status, finalized_at
                            )
                            VALUES (
                                :organization_id, :subscription_id, :client_id,
                                1, :membership_id, 'finalized', now()
                            )
                        """),
                        client,
                    )

            # Another client's snapshot
            other_snapshot_id = await session.scalar(
                insert_snapshot, {**other_client, "version_number": 1}
            )

            # Add item to draft v2
            await session.scalar(
                insert_item, {**client, "snapshot_id": second_snapshot_id}
            )

            # Cross-client or nonexistent snapshot_id is rejected by composite FK
            for invalid_snapshot_id in (other_snapshot_id, uuid4()):
                with pytest.raises(IntegrityError):
                    async with session.begin_nested():
                        await session.execute(
                            insert_item,
                            {**client, "snapshot_id": invalid_snapshot_id},
                        )

            # Hard-deleting a snapshot with child items is blocked (no ON DELETE CASCADE)
            with pytest.raises(IntegrityError):
                async with session.begin_nested():
                    await session.execute(
                        text("DELETE FROM client_financial_snapshots WHERE id = :id"),
                        {"id": snapshot_id},
                    )

            assert (
                await session.scalar(
                    text(f"SELECT count(*) FROM {table} WHERE snapshot_id = :id"),
                    {"id": snapshot_id},
                )
                == 1
            )
            assert (
                await session.scalar(
                    text(f"SELECT count(*) FROM {table} WHERE snapshot_id = :id"),
                    {"id": second_snapshot_id},
                )
                == 1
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
                    "organization_id": client["organization_id"],
                    "table": table,
                    "resource_id": str(first_item_id),
                },
            )
            assert audit_count >= 2  # INSERT + UPDATE
        finally:
            await session.rollback()


async def test_financial_summary_pk_partial_unique_and_auditing(session_factory):
    async with session_factory() as session:
        await session.begin()
        try:
            client, _ = await _seed_org_with_two_clients(session)

            insert_summary = text("""
                INSERT INTO client_financial_summaries
                    (organization_id, subscription_id, client_id, risk_tolerance)
                VALUES (:organization_id, :subscription_id, :client_id, 'moderate')
                RETURNING id
            """)
            summary_id = await session.scalar(insert_summary, client)
            assert isinstance(summary_id, UUID)
            assert summary_id.version == 7
            assert summary_id != client["client_id"]

            # Second active summary for the same client is rejected
            with pytest.raises(IntegrityError):
                async with session.begin_nested():
                    await session.execute(insert_summary, client)

            # Soft-deleting allows creating a new active summary
            await session.execute(
                text("""
                    UPDATE client_financial_summaries
                    SET status = 'deleted', deleted_at = now()
                    WHERE id = :id
                """),
                {"id": summary_id},
            )
            new_summary_id = await session.scalar(insert_summary, client)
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
                    "organization_id": client["organization_id"],
                    "resource_id": str(summary_id),
                },
            )
            assert audit_count == 2  # INSERT + soft-delete UPDATE
        finally:
            await session.rollback()
