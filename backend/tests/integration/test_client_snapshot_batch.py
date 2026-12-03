from contextlib import contextmanager
from decimal import Decimal
from uuid import uuid4

import pytest
from psycopg.errors import CheckViolation

from app.api.v1.routers import clients
from app.dependencies.db import get_connection


def test_snapshot_batches_preserve_values_and_roll_back_on_error(monkeypatch):
    suffix = uuid4().hex
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO t_advisors (username, email, password_hash)
                VALUES (%s, %s, 'test-hash') RETURNING id
                """,
                (f"batch-{suffix}", f"advisor-{suffix}@example.com"),
            )
            advisor_id = cur.fetchone()[0]
            cur.execute(
                """
                INSERT INTO t_clients (advisor_id, name, email, phone_number)
                VALUES (%s, 'Batch test', %s, %s) RETURNING id
                """,
                (advisor_id, f"client-{suffix}@example.com", suffix),
            )
            client_id = cur.fetchone()[0]

        @contextmanager
        def use_transaction(user_id=None, user_type="System"):
            with conn.transaction():
                yield conn

        monkeypatch.setattr(clients, "get_connection", use_transaction)
        snapshot = clients.ClientFinancialSnapshotInput(
            expenses=[
                {"description": " Rent ", "amount": "12.34", "frequency": "monthly"},
                {"description": "Food", "amount": "7.89", "frequency": "weekly"},
            ],
            income=[
                {"description": "Salary", "amount": "100.25", "frequency": "weekly"}
            ],
            assets=[{"description": "Savings", "value": "200.50"}],
            debts=[
                {"description": "Loan", "balance": "45.75", "interest_rate": "3.25"}
            ],
        )
        result = clients.replace_client_financial_snapshot(
            client_id, snapshot, {"id": advisor_id}
        )
        assert [item["description"] for item in result["expenses"]] == ["Rent", "Food"]
        assert result["income"][0]["amount"] == Decimal("100.25")
        assert result["assets"][0]["value"] == Decimal("200.50")
        assert result["debts"][0]["balance"] == Decimal("45.75")
        assert result["debts"][0]["interest_rate"] == Decimal("3.25")

        invalid = clients.ClientDebtInput.model_construct(
            description="Invalid", balance=Decimal(-1), interest_rate=Decimal(3)
        )
        failing_snapshot = snapshot.model_copy(update={"debts": [invalid]})
        with pytest.raises(CheckViolation):
            clients.replace_client_financial_snapshot(
                client_id, failing_snapshot, {"id": advisor_id}
            )
        assert (
            clients.get_client_financial_snapshot(client_id, {"id": advisor_id})
            == result
        )

        empty_result = clients.replace_client_financial_snapshot(
            client_id, clients.ClientFinancialSnapshotInput(), {"id": advisor_id}
        )
        assert all(
            not empty_result[name] for name in ("expenses", "income", "assets", "debts")
        )
    finally:
        conn.rollback()
        conn.close()
