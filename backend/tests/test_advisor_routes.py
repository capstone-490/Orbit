from datetime import date
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from psycopg import OperationalError
from psycopg.rows import dict_row

from app.api.v1.routers import advisors
from app.auth import get_current_advisor
from app.main import app


@pytest.fixture
def client():
    previous_override = app.dependency_overrides.get(get_current_advisor)
    app.dependency_overrides[get_current_advisor] = lambda: {"id": 2}
    try:
        with TestClient(app, base_url="http://testserver/api/v1") as test_client:
            yield test_client
    finally:
        if previous_override is None:
            app.dependency_overrides.pop(get_current_advisor, None)
        else:
            app.dependency_overrides[get_current_advisor] = previous_override


@pytest.fixture
def mock_db(monkeypatch):
    connection = MagicMock()
    cursor = MagicMock()
    connection.__enter__.return_value = connection
    connection.cursor.return_value.__enter__.return_value = cursor
    monkeypatch.setattr(
        advisors, "get_connection", lambda user_id=None, user_type="System": connection
    )
    return connection, cursor


def normalize_sql(query: str) -> str:
    return " ".join(query.lower().split())


def test_list_advisor_tasks_returns_client_names(mock_db, client):
    _, cursor = mock_db
    cursor.fetchall.return_value = [
        {
            "id": 1,
            "advisorId": 2,
            "taskTitle": "Call client",
            "dueDate": "2026-10-28",
            "status": "TO_DO",
            "category": "Presentations",
            "priority": "Medium",
            "createdAt": "2026-10-28T10:00:00",
            "clientId": 10,
            "clientName": "Sarah Smith",
        }
    ]

    response = client.get("/advisors/2/tasks")

    assert response.status_code == 200
    assert response.json()[0]["clientName"] == "Sarah Smith"
    assert response.json()[0]["status"] == "TO_DO"
    assert "tag" not in response.json()[0]
    query, params = cursor.execute.call_args.args
    assert "LEFT JOIN t_clients" in query
    assert "t.tag" not in query
    assert "t.category = %(category)s" in query
    assert params == {"advisor_id": 2, "client_id": None, "category": None}


def test_list_advisor_tasks_filters_by_client_and_category(mock_db, client):
    _, cursor = mock_db
    cursor.fetchall.return_value = []

    response = client.get(
        "/advisors/2/tasks",
        params={"client_id": 10, "category": "Follow-ups"},
    )

    assert response.status_code == 200
    query, params = cursor.execute.call_args.args
    assert "t.client_id = %(client_id)s" in query
    assert "t.category = %(category)s" in query
    assert params == {"advisor_id": 2, "client_id": 10, "category": "Follow-ups"}


def test_list_advisor_tasks_completed_filter(mock_db, client):
    _, cursor = mock_db
    cursor.fetchall.return_value = []

    response = client.get(
        "/advisors/2/tasks",
        params={"client_id": 10, "category": "Completed"},
    )

    assert response.status_code == 200
    query, params = cursor.execute.call_args.args
    assert "t.status = 'COMPLETED'" in query
    assert params == {"advisor_id": 2, "client_id": 10, "category": "Completed"}


def test_list_advisor_tasks_rejects_another_advisor(client):
    response = client.get("/advisors/1/tasks")

    assert response.status_code == 403


def test_create_advisor_task_returns_created_task(mock_db, client):
    connection, cursor = mock_db
    cursor.fetchone.return_value = {
        "id": 8,
        "advisorId": 2,
        "taskTitle": "Review portfolio",
        "dueDate": "2026-11-20",
        "status": "TO_DO",
        "category": "Follow-ups",
        "priority": "High",
        "clientId": 10,
        "clientName": "Sarah Smith",
    }

    response = client.post(
        "/advisors/2/tasks",
        json={
            "taskTitle": " Review portfolio ",
            "dueDate": "2026-11-20",
            "clientId": 10,
            "category": "Follow-ups",
            "priority": "High",
        },
    )

    assert response.status_code == 201
    assert response.json()["taskTitle"] == "Review portfolio"
    assert response.json()["clientName"] == "Sarah Smith"
    query, params = cursor.execute.call_args.args
    assert "INSERT INTO t_tasks" in query
    assert "advisor_id = %s" in query
    assert params == (
        2,
        10,
        "Review portfolio",
        date(2026, 11, 20),
        "Follow-ups",
        "High",
        10,
        10,
        2,
    )
    connection.commit.assert_called_once()


def test_create_advisor_task_rejects_another_advisors_client(mock_db, client):
    _, cursor = mock_db
    cursor.fetchone.return_value = None

    response = client.post(
        "/advisors/2/tasks",
        json={
            "taskTitle": "Review portfolio",
            "dueDate": "2026-11-20",
            "clientId": 10,
            "category": "Follow-ups",
            "priority": "High",
        },
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Client not found for advisor"}


def test_create_advisor_task_rejects_a_mismatched_advisor(client):
    response = client.post(
        "/advisors/1/tasks",
        json={"taskTitle": "Review portfolio", "dueDate": "2026-11-20"},
    )

    assert response.status_code == 403


@pytest.mark.parametrize(
    "payload",
    [
        {"taskTitle": "   ", "dueDate": "2026-11-20"},
        {"taskTitle": "Missing due date"},
        {"taskTitle": "Invalid due date", "dueDate": "not-a-date"},
    ],
)
def test_create_advisor_task_validates_required_fields(mock_db, client, payload):
    _, cursor = mock_db

    response = client.post("/advisors/2/tasks", json=payload)

    assert response.status_code == 422
    cursor.execute.assert_not_called()


def test_list_advisor_schedule_returns_dict_rows(mock_db, client):
    _, cursor = mock_db
    cursor.fetchall.return_value = [
        {
            "id": 3,
            "time": "2026-10-28T14:00:00",
            "duration": "30 mins",
            "clientName": "Sarah Smith",
            "clientId": 10,
            "category": "Review",
            "agenda": "Review account",
            "completionStatus": "Scheduled",
            "locationOrPlatform": "Zoom",
        }
    ]

    response = client.get("/advisors/2/schedule")

    assert response.status_code == 200
    assert response.json()[0]["time"] == "2026-10-28T14:00:00"
    assert response.json()[0]["completionStatus"] == "Scheduled"
    assert "statusText" not in response.json()[0]
    assert "actionButtonLabel" not in response.json()[0]
    query, params = cursor.execute.call_args.args
    assert "JOIN t_clients" in query
    assert "completion_status" in query
    assert "status_text" not in query
    assert "action_button_label" not in query
    assert params == (2,)


def test_list_advisor_clients_returns_rows(mock_db, client):
    connection, cursor = mock_db
    cursor.fetchall.return_value = [
        {
            "id": 10,
            "name": "Sarah Smith",
            "age": 42,
            "createdAt": "2026-10-28T17:57:27+00:00",
        }
    ]

    response = client.get("/advisors/2/clients")

    assert response.status_code == 200
    assert response.json() == [
        {
            "id": 10,
            "name": "Sarah Smith",
            "age": 42,
            "createdAt": "2026-10-28T17:57:27+00:00",
        }
    ]
    query, params = cursor.execute.call_args.args
    assert "WHERE advisor_id = %s" in query
    assert "age" in query
    assert "date_of_birth" not in query
    assert params == (2,)
    assert connection.cursor.call_args.kwargs == {"row_factory": dict_row}


def test_update_task_status_persists_and_returns_updated_task(mock_db, client):
    connection, cursor = mock_db
    cursor.fetchone.return_value = {"id": 1, "status": "IN_PROGRESS"}

    response = client.patch("/advisors/tasks/1", json={"status": "IN_PROGRESS"})

    assert response.status_code == 200
    assert response.json() == {"id": 1, "status": "IN_PROGRESS"}
    query, params = cursor.execute.call_args.args
    assert "UPDATE t_tasks" in query
    assert "SET status = %s" in query
    assert params == ("IN_PROGRESS", 1, 2)
    connection.commit.assert_called_once()


def test_update_task_status_returns_404_for_missing_task(mock_db, client):
    _, cursor = mock_db
    cursor.fetchone.return_value = None

    response = client.patch("/advisors/tasks/999", json={"status": "COMPLETED"})

    assert response.status_code == 404
    assert response.json() == {"detail": "Task not found"}


@pytest.mark.parametrize("status", ["TO_DO", "IN_PROGRESS", "IN_REVIEW", "COMPLETED"])
def test_update_task_status_accepts_supported_values(mock_db, client, status):
    _, cursor = mock_db
    cursor.fetchone.return_value = {"id": 1, "status": status}

    response = client.patch("/advisors/tasks/1", json={"status": status})

    assert response.status_code == 200
    assert response.json()["status"] == status


def test_update_task_priority_and_category(mock_db, client):
    _, cursor = mock_db
    cursor.fetchone.return_value = {
        "id": 1,
        "priority": "High",
        "category": "Follow-ups",
    }

    response = client.patch(
        "/advisors/tasks/1",
        json={"priority": "High", "category": "Follow-ups"},
    )

    assert response.status_code == 200
    query, params = cursor.execute.call_args.args
    assert "SET category = %s, priority = %s" in query
    assert params == ("Follow-ups", "High", 1, 2)


def test_update_task_rejects_empty_payload(client):
    response = client.patch("/advisors/tasks/1", json={})

    assert response.status_code == 422


def test_update_task_status_rejects_unsupported_value(client):
    response = client.patch("/advisors/tasks/1", json={"status": "BLOCKED"})

    assert response.status_code == 422


def test_update_task_status_reports_database_errors(mock_db, client):
    _, cursor = mock_db
    cursor.execute.side_effect = OperationalError("database unavailable")

    response = client.patch("/advisors/tasks/1", json={"status": "TO_DO"})

    assert response.status_code == 500
    assert response.json() == {
        "detail": "An internal database error occurred. Please try again later."
    }


@pytest.mark.parametrize(
    ("path", "method"),
    [
        ("/advisors/2/tasks", "get"),
        ("/advisors/1/schedule", "get"),
        ("/advisors/1/clients", "get"),
    ],
)
def test_advisor_routes_report_database_errors(mock_db, client, path, method):
    _, cursor = mock_db
    cursor.execute.side_effect = OperationalError("database unavailable")

    response = getattr(client, method)(path)

    assert response.status_code == 500
