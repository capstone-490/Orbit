# AI assistance used; to identify test cases and develop test assertions; tests were reviewed and validated locally
# 50% or more AI-generated
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.api.v1.routers import goals
from app.auth import create_access_token
from app.main import app


GOALS_URL = "/api/v1/clients/1/goals"
GOAL_TYPES_URL = "/api/v1/goals/types"

COLUMNS = [
    "id",
    "client_id",
    "name",
    "duration",
    "type",
    "category",
    "created_at",
    "updated_at",
]

GOAL_DATE = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)

GOAL_PAYLOAD = {
    "goals": [
        {
            "duration": "Short-term",
            "type": "emergency_fund",
        }
    ]
}

GOAL_ROW = (
    1,
    1,
    "Emergency Fund",
    "Short-term",
    "emergency_fund",
    "Emergency Fund",
    GOAL_DATE,
    GOAL_DATE,
)


@pytest.fixture
def goals_client():
    return TestClient(
        app,
        headers={"Authorization": f"Bearer {create_access_token(1)}"},
    )


@pytest.fixture
def mock_db(monkeypatch):
    conn = MagicMock()
    cursor = MagicMock()

    conn.__enter__.return_value = conn
    conn.cursor.return_value.__enter__.return_value = cursor

    cursor.description = [
        SimpleNamespace(name=name) for name in COLUMNS
    ]

    monkeypatch.setattr(
        goals,
        "get_connection",
        lambda user_id=None, user_type="System": conn,
    )

    return cursor


def test_list_goal_types(goals_client, mock_db):
    mock_db.description = [
        SimpleNamespace(name=name)
        for name in ["code", "name", "duration", "category"]
    ]

    mock_db.fetchall.return_value = [
        (
            "emergency_fund",
            "Emergency Fund",
            "Short-term",
            "Emergency Fund",
        ),
        (
            "buy_home",
            "Buy a Home",
            "Medium-term",
            "Real Estate",
        ),
        (
            "retirement",
            "Retirement",
            "Long-term",
            "Core Target",
        ),
    ]

    response = goals_client.get(GOAL_TYPES_URL)

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 3
    assert data[0]["code"] == "emergency_fund"

    assert {goal["duration"] for goal in data} == {
        "Short-term",
        "Medium-term",
        "Long-term",
    }


def test_get_client_goals(goals_client, mock_db):
    mock_db.fetchone.return_value = (1,)
    mock_db.fetchall.return_value = [GOAL_ROW]

    response = goals_client.get(GOALS_URL)

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 1
    assert data[0]["id"] == 1
    assert data[0]["client_id"] == 1
    assert data[0]["name"] == "Emergency Fund"
    assert data[0]["duration"] == "Short-term"
    assert data[0]["type"] == "emergency_fund"
    assert data[0]["category"] == "Emergency Fund"


def test_get_empty_client_goals(goals_client, mock_db):
    mock_db.fetchone.return_value = (1,)
    mock_db.fetchall.return_value = []

    response = goals_client.get(GOALS_URL)

    assert response.status_code == 200
    assert response.json() == []


def test_create_predefined_goal(goals_client, mock_db):
    mock_db.fetchone.side_effect = [
        (1,),
        ("Emergency Fund", "Emergency Fund"),
        GOAL_ROW,
    ]

    response = goals_client.post(
        GOALS_URL,
        json=GOAL_PAYLOAD,
    )

    assert response.status_code == 201

    data = response.json()

    assert len(data["goals"]) == 1

    goal = data["goals"][0]

    assert goal["client_id"] == 1
    assert goal["name"] == "Emergency Fund"
    assert goal["duration"] == "Short-term"
    assert goal["type"] == "emergency_fund"
    assert goal["category"] == "Emergency Fund"

    assert mock_db.execute.call_count == 3

    query, params = mock_db.execute.call_args.args

    assert "INSERT INTO t_goals" in query
    assert params["client_id"] == 1
    assert params["duration"] == "Short-term"
    assert params["type"] == "emergency_fund"
    assert params["category"] == "Emergency Fund"


def test_create_custom_goal(goals_client, mock_db):
    custom_goal = (
        2,
        1,
        "Start a business",
        "Long-term",
        "other",
        "Other",
        GOAL_DATE,
        GOAL_DATE,
    )

    mock_db.fetchone.side_effect = [
        (1,),
        custom_goal,
    ]

    response = goals_client.post(
        GOALS_URL,
        json={
            "goals": [
                {
                    "duration": "Long-term",
                    "type": "other",
                    "name": "Start a business",
                }
            ]
        },
    )

    assert response.status_code == 201

    goal = response.json()["goals"][0]

    assert goal["name"] == "Start a business"
    assert goal["duration"] == "Long-term"
    assert goal["type"] == "other"
    assert goal["category"] == "Other"

    query, params = mock_db.execute.call_args.args

    assert "INSERT INTO t_goals" in query
    assert params["name"] == "Start a business"
    assert params["category"] == "Other"


def test_create_custom_goal_without_name(goals_client, mock_db):
    mock_db.fetchone.return_value = (1,)

    response = goals_client.post(
        GOALS_URL,
        json={
            "goals": [
                {
                    "duration": "Long-term",
                    "type": "other",
                }
            ]
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "A description is required for Other goals"
    )

    mock_db.execute.assert_called_once()


@pytest.mark.parametrize(
    "duration,goal_type",
    [
        ("Short-term", "invalid_goal"),
        ("Short-term", "retirement"),
    ],
)
def test_create_invalid_goal(
    goals_client,
    mock_db,
    duration,
    goal_type,
):
    mock_db.fetchone.side_effect = [
        (1,),
        None,
    ]

    response = goals_client.post(
        GOALS_URL,
        json={
            "goals": [
                {
                    "duration": duration,
                    "type": goal_type,
                }
            ]
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "Invalid goal type for the selected duration"
    )

    assert mock_db.execute.call_count == 2

    query, params = mock_db.execute.call_args.args

    assert "FROM public.goal_types" in query
    assert params["code"] == goal_type
    assert params["duration"] == duration

def test_delete_goal(goals_client, mock_db):
    mock_db.fetchone.side_effect = [
        (1,),
        (1,),
    ]

    response = goals_client.delete(f"{GOALS_URL}/1")

    assert response.status_code == 200
    assert response.json()["message"] == (
        "Financial goal deleted successfully"
    )

    assert mock_db.execute.call_count == 2

    query, params = mock_db.execute.call_args.args

    assert "DELETE FROM t_goals" in query
    assert params["goal_id"] == 1
    assert params["client_id"] == 1


@pytest.mark.parametrize("method", ["GET", "POST", "DELETE"])
def test_goals_other_advisor_forbidden(mock_db, method):
    other_advisor = TestClient(
        app,
        headers={"Authorization": f"Bearer {create_access_token(2)}"},
    )

    mock_db.fetchone.return_value = None

    url = f"{GOALS_URL}/1" if method == "DELETE" else GOALS_URL

    kwargs = {"json": GOAL_PAYLOAD} if method == "POST" else {}

    response = other_advisor.request(
        method,
        url,
        **kwargs,
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Client not found"

    mock_db.execute.assert_called_once()

    query, params = mock_db.execute.call_args.args

    assert "AND advisor_id = %(advisor_id)s" in query
    assert params["advisor_id"] == 2
    assert params["client_id"] == 1