from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.api.v1.routers import protection_needs
from app.auth import create_access_token
from app.main import app

PROTECTION_URL = "/api/v1/clients/1/protection-needs"

COLUMNS = [
    "id",
    "client_id",
    "type",
    "amount",
    "secured",
    "created_at",
    "updated_at",
]

PROTECTION_DATE = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)

PROTECTION_PAYLOAD = {
    "type": "Emergency Fund",
    "amount": 15000,
    "secured": False,
}

PROTECTION_ROW = (
    1,
    1,
    "Emergency Fund",
    Decimal("15000.00"),
    False,
    PROTECTION_DATE,
    PROTECTION_DATE,
)


@pytest.fixture
def protection_client():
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

    cursor.description = [SimpleNamespace(name=name) for name in COLUMNS]

    monkeypatch.setattr(
        protection_needs,
        "get_connection",
        lambda user_id=None, user_type="System": conn,
    )

    return cursor


def test_get_empty_protection_needs(protection_client, mock_db):
    mock_db.fetchone.return_value = (1,)
    mock_db.fetchall.return_value = []

    response = protection_client.get(PROTECTION_URL)

    assert response.status_code == 200
    assert response.json() == []


def test_get_protection_needs(protection_client, mock_db):
    mock_db.fetchone.return_value = (1,)
    mock_db.fetchall.return_value = [PROTECTION_ROW]

    response = protection_client.get(PROTECTION_URL)

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 1
    assert data[0]["id"] == 1
    assert data[0]["client_id"] == 1
    assert data[0]["type"] == "Emergency Fund"
    assert data[0]["amount"] == 15000
    assert data[0]["secured"] is False


def test_create_protection_needs(protection_client, mock_db):
    second_protection = (
        2,
        1,
        "Debt Repayment",
        Decimal("42000.00"),
        True,
        PROTECTION_DATE,
        PROTECTION_DATE,
    )

    mock_db.fetchone.side_effect = [
        (1,),
        PROTECTION_ROW,
        second_protection,
    ]

    response = protection_client.post(
        PROTECTION_URL,
        json={
            "protection_needs": [
                PROTECTION_PAYLOAD,
                {
                    "type": "Debt Repayment",
                    "amount": 42000,
                    "secured": True,
                },
            ]
        },
    )

    assert response.status_code == 201

    data = response.json()["protection_needs"]

    assert len(data) == 2

    assert data[0]["type"] == "Emergency Fund"
    assert data[0]["amount"] == 15000
    assert data[0]["secured"] is False

    assert data[1]["type"] == "Debt Repayment"
    assert data[1]["amount"] == 42000
    assert data[1]["secured"] is True

    assert mock_db.execute.call_count == 3

    query, params = mock_db.execute.call_args.args

    assert "INSERT INTO t_protection_needs" in query
    assert params["client_id"] == 1
    assert params["type"] == "Debt Repayment"
    assert params["amount"] == Decimal(42000)
    assert params["secured"] is True


def test_update_protection_need(protection_client, mock_db):
    updated_protection = (
        1,
        1,
        "Emergency Fund",
        Decimal("30000.00"),
        True,
        PROTECTION_DATE,
        PROTECTION_DATE,
    )

    mock_db.fetchone.side_effect = [
        (1,),
        updated_protection,
    ]

    response = protection_client.put(
        f"{PROTECTION_URL}/1",
        json={
            "type": "Emergency Fund",
            "amount": 30000,
            "secured": True,
        },
    )

    assert response.status_code == 200

    data = response.json()["protection_need"]

    assert data["id"] == 1
    assert data["type"] == "Emergency Fund"
    assert data["amount"] == 30000
    assert data["secured"] is True

    query, params = mock_db.execute.call_args.args

    assert "UPDATE t_protection_needs" in query
    assert "updated_at = now()" in query
    assert params["protection_id"] == 1
    assert params["client_id"] == 1
    assert params["amount"] == Decimal(30000)
    assert params["secured"] is True


def test_delete_protection_need(protection_client, mock_db):
    mock_db.fetchone.side_effect = [
        (1,),
        (1,),
    ]

    response = protection_client.delete(f"{PROTECTION_URL}/1")

    assert response.status_code == 200
    assert response.json()["message"] == ("Protection need deleted successfully")

    assert mock_db.execute.call_count == 2

    query, params = mock_db.execute.call_args.args

    assert "DELETE FROM t_protection_needs" in query
    assert params["protection_id"] == 1
    assert params["client_id"] == 1


@pytest.mark.parametrize(
    "invalid_fields",
    [
        {"amount": -1000},
        {"type": "Invalid Protection"},
        {"secured": "invalid"},
    ],
)
def test_invalid_protection_need(
    protection_client,
    mock_db,
    invalid_fields,
):
    payload = {**PROTECTION_PAYLOAD, **invalid_fields}

    response = protection_client.post(
        PROTECTION_URL,
        json={"protection_needs": [payload]},
    )

    assert response.status_code == 422

    mock_db.execute.assert_not_called()


@pytest.mark.parametrize("method", ["GET", "POST", "PUT", "DELETE"])
def test_unauthorized_advisor_access(mock_db, method):
    other_advisor = TestClient(
        app,
        headers={"Authorization": f"Bearer {create_access_token(2)}"},
    )

    mock_db.fetchone.return_value = None

    url = f"{PROTECTION_URL}/1" if method in ["PUT", "DELETE"] else PROTECTION_URL

    kwargs = {}

    if method == "POST":
        kwargs["json"] = {"protection_needs": [PROTECTION_PAYLOAD]}
    elif method == "PUT":
        kwargs["json"] = PROTECTION_PAYLOAD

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
