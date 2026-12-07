# 50% or more AI-generated code

from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.routers import client_presentations
from app.auth import get_current_advisor


@pytest.fixture
def presentations_client():
    app = FastAPI()
    app.include_router(client_presentations.router)
    app.dependency_overrides[get_current_advisor] = lambda: {"id": 2}
    return TestClient(app)


def build_mock_db(monkeypatch):
    conn = MagicMock()
    cursor = MagicMock()
    conn.__enter__.return_value = conn
    conn.cursor.return_value.__enter__.return_value = cursor
    monkeypatch.setattr(
        client_presentations,
        "get_connection",
        lambda user_id=None, user_type="System": conn,
    )
    return cursor


def test_list_presentations_includes_shared_catalog_and_client_status(
    presentations_client, monkeypatch
):
    cursor = build_mock_db(monkeypatch)
    completed_date = datetime(2026, 11, 20, 16, 30, tzinfo=UTC)
    updated_at = datetime(2026, 11, 20, tzinfo=UTC)
    cursor.fetchall.return_value = [
        (
            "corporate-introduction",
            "Corporate Introduction",
            "Corporate Introduction",
            None,
            "completed",
            completed_date,
            updated_at,
        ),
        (
            "fc1-investment",
            "FC1 Investment",
            "Investment Education",
            None,
            "not_started",
            None,
            None,
        ),
        ("fc2-tax", "FC2 Tax", "Tax Education", None, "not_started", None, None),
        (
            "fc3-insurance",
            "FC3 Insurance",
            "Insurance Education",
            None,
            "not_started",
            None,
            None,
        ),
    ]

    response = presentations_client.get("/clients/42/presentations")

    assert response.status_code == 200
    presentations = response.json()
    assert [item["name"] for item in presentations] == [
        "Corporate Introduction",
        "FC1 Investment",
        "FC2 Tax",
        "FC3 Insurance",
    ]
    assert presentations[0]["status"] == "completed"
    assert presentations[0]["completed_at"] == "2026-11-20T16:30:00+00:00"
    assert presentations[1]["status"] == "not_started"
    query, params = cursor.execute.call_args.args
    assert "c.advisor_id = %(advisor_id)s" in query
    assert params == {"client_id": 42, "advisor_id": 2}


def test_update_status_is_scoped_to_current_advisor(presentations_client, monkeypatch):
    cursor = build_mock_db(monkeypatch)
    cursor.fetchone.return_value = (
        "completed",
        datetime(2026, 11, 29, 21, 45, tzinfo=UTC),
        datetime(2026, 11, 29, tzinfo=UTC),
    )

    response = presentations_client.put(
        "/clients/42/presentations/fc2-tax",
        json={"status": "completed"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    assert response.json()["completed_at"] == "2026-11-29T21:45:00+00:00"
    query, params = cursor.execute.call_args.args
    assert "c.advisor_id = %(advisor_id)s" in query
    assert "THEN NOW()" in query
    assert "CURRENT_DATE" not in query
    assert params["client_id"] == 42
    assert params["advisor_id"] == 2
    assert params["presentation_slug"] == "fc2-tax"


def test_update_status_hides_clients_owned_by_another_advisor(
    presentations_client, monkeypatch
):
    cursor = build_mock_db(monkeypatch)
    cursor.fetchone.return_value = None

    response = presentations_client.put(
        "/clients/42/presentations/fc2-tax",
        json={"status": "completed"},
    )

    assert response.status_code == 404


def test_update_status_rejects_unknown_status(presentations_client, monkeypatch):
    cursor = build_mock_db(monkeypatch)

    response = presentations_client.put(
        "/clients/42/presentations/fc2-tax",
        json={"status": "skipped"},
    )

    assert response.status_code == 422
    cursor.execute.assert_not_called()


def test_list_presentations_hides_clients_owned_by_another_advisor(
    presentations_client, monkeypatch
):
    cursor = build_mock_db(monkeypatch)
    cursor.fetchall.return_value = []

    response = presentations_client.get("/clients/42/presentations")

    assert response.status_code == 404
    query, params = cursor.execute.call_args.args
    assert "c.advisor_id = %(advisor_id)s" in query
    assert params["advisor_id"] == 2
