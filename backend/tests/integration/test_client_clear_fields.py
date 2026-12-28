from contextlib import contextmanager
from uuid import uuid4

from app.api.v1.routers import clients
from app.dependencies.db import get_connection


def test_clear_optional_fields_preserves_unchanged_client_data(monkeypatch):
    suffix = uuid4().hex
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO t_advisors (username, email, password_hash)
                VALUES (%s, %s, 'test-hash') RETURNING id
                """,
                (f"clear-{suffix}", f"advisor-{suffix}@example.com"),
            )
            advisor_id = cur.fetchone()[0]
            cur.execute(
                """
                INSERT INTO t_clients
                    (advisor_id, name, email, phone_number, address, age, occupation, timeline)
                VALUES (%s, 'Test', %s, %s, 'Address', 42, 'Teacher', 'Financial Plan')
                RETURNING id
                """,
                (advisor_id, f"client-{suffix}@example.com", suffix),
            )
            client_id = cur.fetchone()[0]
            cur.execute(
                """
                INSERT INTO t_client_financial_summaries
                    (client_id, annual_income, risk_tolerance, target_retirement_age)
                VALUES (%s, 100, 'Moderate', 65)
                """,
                (client_id,),
            )

        @contextmanager
        def use_transaction(user_id=None, user_type="System"):
            yield conn

        monkeypatch.setattr(clients, "get_connection", use_transaction)
        result = clients.update_client(
            client_id,
            clients.ClientUpdate(
                address=None,
                date_of_birth=None,
                occupation=None,
                timeline=None,
                annual_income=None,
                risk_tolerance=None,
                target_retirement_age=None,
            ),
            {"id": advisor_id},
        )
        for field in (
            "address",
            "age",
            "occupation",
            "timeline",
            "annual_income",
            "risk_tolerance",
            "target_retirement_age",
        ):
            assert result[field] is None
        assert result["name"] == "Test"
        assert result["email"] == f"client-{suffix}@example.com"
    finally:
        conn.rollback()
        conn.close()
