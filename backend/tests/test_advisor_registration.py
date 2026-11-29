from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from psycopg.errors import UniqueViolation

from app.core.security.passwords import hash_password, verify_password
from app.main import app

client = TestClient(app)

VALID_ADVISOR = {
    "username": "Test Advisor",
    "email": "advisor@example.com",
    "password": "SecurePassword123!",
}


def _mock_db_cursor(
    *, fetchone_value=None, side_effect=None
) -> tuple[MagicMock, MagicMock]:
    cursor = MagicMock()
    cursor.fetchone.return_value = fetchone_value
    if side_effect is not None:
        cursor.execute.side_effect = side_effect
    conn = MagicMock()
    conn.__enter__.return_value = conn
    conn.cursor.return_value.__enter__.return_value = cursor
    return conn, cursor


def test_password_hashing_roundtrip():
    password = "SecurePassword123!"
    hashed = hash_password(password)

    assert hashed != password
    assert hashed.startswith("pbkdf2_sha256$")
    assert verify_password(password, hashed)
    assert not verify_password("WrongPassword123!", hashed)


@patch("app.api.v1.routers.advisor_registrations.get_connection")
def test_register_advisor_success(mock_get_connection):
    conn, cursor = _mock_db_cursor(
        fetchone_value=(1, "Test Advisor", "advisor@example.com")
    )
    mock_get_connection.return_value = conn

    response = client.post("/api/v1/auth/register", json=VALID_ADVISOR)

    assert response.status_code == 201
    assert response.json() == {
        "id": 1,
        "username": "Test Advisor",
        "email": "advisor@example.com",
    }
    inserted_username, inserted_email, inserted_hash = cursor.execute.call_args.args[1]
    assert (inserted_username, inserted_email) == (
        "Test Advisor",
        "advisor@example.com",
    )
    assert verify_password(VALID_ADVISOR["password"], inserted_hash)


@pytest.mark.parametrize(
    "override",
    [
        {"email": "not-an-email"},
        {"password": "short"},
        {"username": "   "},
        {"username": None},
    ],
    ids=["invalid_email", "short_password", "blank_username", "missing_username"],
)
def test_register_advisor_validation_errors(override: dict):
    payload = {**VALID_ADVISOR, **override}
    if override.get("username") is None:
        payload.pop("username", None)

    response = client.post("/api/v1/auth/register", json=payload)

    assert response.status_code == 422


@patch("app.api.v1.routers.advisor_registrations.get_connection")
def test_register_advisor_duplicate_email_returns_409(mock_get_connection):
    conn, _ = _mock_db_cursor(side_effect=UniqueViolation("duplicate key"))
    mock_get_connection.return_value = conn

    response = client.post("/api/v1/auth/register", json=VALID_ADVISOR)

    assert response.status_code == 409
    assert response.json()["detail"] == "An account with this email already exists."
