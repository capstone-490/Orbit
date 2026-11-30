# 50% or more AI-generated code

from datetime import UTC, date, datetime
from unittest.mock import MagicMock

from app.api.v1.routers import client_presentations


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
    api_client, monkeypatch
):
    cursor = build_mock_db(monkeypatch)
    completed_date = date(2026, 11, 20)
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

    response = api_client().get("/clients/42/presentations")

    assert response.status_code == 200
    presentations = response.json()
    assert [item["name"] for item in presentations] == [
        "Corporate Introduction",
        "FC1 Investment",
        "FC2 Tax",
        "FC3 Insurance",
    ]
    assert presentations[0]["status"] == "completed"
    assert presentations[0]["completed_at"] == "2026-11-20"
    assert presentations[1]["status"] == "not_started"
    query, params = cursor.execute.call_args.args
    assert "c.advisor_id = %(advisor_id)s" in query
    assert params == {"client_id": 42, "advisor_id": 2}


def test_update_status_is_scoped_to_current_advisor(api_client, monkeypatch):
    cursor = build_mock_db(monkeypatch)
    cursor.fetchone.return_value = (
        "completed",
        date(2026, 11, 29),
        datetime(2026, 11, 29, tzinfo=UTC),
    )

    response = api_client().put(
        "/clients/42/presentations/fc2-tax",
        json={"status": "completed"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    assert response.json()["completed_at"] == "2026-11-29"
    query, params = cursor.execute.call_args.args
    assert "c.advisor_id = %(advisor_id)s" in query
    assert params["client_id"] == 42
    assert params["advisor_id"] == 2
    assert params["presentation_slug"] == "fc2-tax"


def test_update_status_hides_clients_owned_by_another_advisor(api_client, monkeypatch):
    cursor = build_mock_db(monkeypatch)
    cursor.fetchone.return_value = None

    response = api_client().put(
        "/clients/42/presentations/fc2-tax",
        json={"status": "completed"},
    )

    assert response.status_code == 404


def test_update_status_rejects_unknown_status(api_client, monkeypatch):
    cursor = build_mock_db(monkeypatch)

    response = api_client().put(
        "/clients/42/presentations/fc2-tax",
        json={"status": "skipped"},
    )

    assert response.status_code == 422
    cursor.execute.assert_not_called()


def test_list_presentations_hides_clients_owned_by_another_advisor(
    api_client, monkeypatch
):
    cursor = build_mock_db(monkeypatch)
    cursor.fetchall.return_value = []

    response = api_client().get("/clients/42/presentations")

    assert response.status_code == 404
    query, params = cursor.execute.call_args.args
    assert "c.advisor_id = %(advisor_id)s" in query
    assert params["advisor_id"] == 2
