from contextlib import contextmanager
from uuid import uuid4

from app.api.v1.routers import clients
from app.dependencies.db import get_connection


def test_client_update_uses_transaction_time_in_non_utc_session(monkeypatch):
    suffix = uuid4().hex

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL TIME ZONE 'America/New_York'")
            cur.execute("SELECT now()")
            transaction_time = cur.fetchone()[0]
            cur.execute(
                """
                INSERT INTO t_advisors (username, email, password_hash)
                VALUES (%s, %s, 'test-hash') RETURNING id
                """,
                (f"timestamp-{suffix}", f"advisor-{suffix}@example.com"),
            )
            advisor_id = cur.fetchone()[0]
            cur.execute(
                """
                INSERT INTO t_clients (advisor_id, name, email, phone_number)
                VALUES (%s, 'Test', %s, %s) RETURNING id
                """,
                (advisor_id, f"client-{suffix}@example.com", suffix),
            )
            client_id = cur.fetchone()[0]
            cur.execute(
                "INSERT INTO t_client_financial_summaries (client_id, annual_income) VALUES (%s, 1)",
                (client_id,),
            )

        @contextmanager
        def use_transaction(user_id=None, user_type="System"):
            yield conn

        monkeypatch.setattr(clients, "get_connection", use_transaction)
        clients.update_client(
            client_id,
            clients.ClientUpdate(name="Updated", annual_income=2),
            {"id": advisor_id},
        )

        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT c.updated_at, s.updated_at
                FROM t_clients c
                JOIN t_client_financial_summaries s ON s.client_id = c.id
                WHERE c.id = %s
                """,
                (client_id,),
            )
            client_updated, summary_updated = cur.fetchone()
        assert client_updated == transaction_time
        assert summary_updated == transaction_time
    finally:
        conn.rollback()
        conn.close()
