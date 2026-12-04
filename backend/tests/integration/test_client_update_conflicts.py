from contextlib import contextmanager
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.v1.routers import clients
from app.auth import get_current_advisor
from app.dependencies.db import get_connection
from app.main import create_application


@pytest.mark.parametrize("field", ["email", "phone_number"])
def test_duplicate_client_update_returns_conflict_and_preserves_data(
    monkeypatch, field
):
    suffix = uuid4().hex
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO t_advisors (username, email, password_hash)
                VALUES (%s, %s, 'test-hash') RETURNING id
                """,
                (f"conflict-{suffix}", f"advisor-{suffix}@example.com"),
            )
            advisor_id = cur.fetchone()[0]
            client_ids = []
            for index in (1, 2):
                cur.execute(
                    """
                    INSERT INTO t_clients (advisor_id, name, email, phone_number)
                    VALUES (%s, %s, %s, %s) RETURNING id
                    """,
                    (
                        advisor_id,
                        f"Client {index}",
                        f"client-{index}-{suffix}@example.com",
                        f"{index}{suffix[:16]}",
                    ),
                )
                client_ids.append(cur.fetchone()[0])
            cur.execute(
                "INSERT INTO t_client_financial_summaries (client_id, annual_income) VALUES (%s, 1)",
                (client_ids[0],),
            )

        @contextmanager
        def use_transaction(user_id=None, user_type="System"):
            with conn.transaction():
                yield conn

        monkeypatch.setattr(clients, "get_connection", use_transaction)
        application = create_application()
        application.dependency_overrides[get_current_advisor] = lambda: {
            "id": advisor_id
        }
        duplicate = (
            f"client-2-{suffix}@example.com" if field == "email" else f"2{suffix[:16]}"
        )
        with TestClient(application, raise_server_exceptions=False) as client:
            response = client.patch(
                f"/api/v1/clients/{client_ids[0]}",
                json={field: duplicate, "annual_income": 2},
            )

        assert response.status_code == 409
        assert response.json() == {
            "detail": "A client with this email or phone number already exists."
        }
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT c.email, c.phone_number, s.annual_income
                FROM t_clients c
                JOIN t_client_financial_summaries s ON s.client_id = c.id
                WHERE c.id = %s
                """,
                (client_ids[0],),
            )
            assert cur.fetchone() == (
                f"client-1-{suffix}@example.com",
                f"1{suffix[:16]}",
                1,
            )
    finally:
        conn.rollback()
        conn.close()
