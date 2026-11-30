# Below 50% AI-generated
import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from google.auth.exceptions import RefreshError

from app.api.v2.routers import google_oauth as oauth
from app.api.versions import APIVersion, api_prefix
from app.auth import create_access_token
from app.core.config import settings
from app.core.security.token_cipher import decrypt_token, encrypt_token
from app.main import app

API_VERSION = APIVersion.V2
PREFIX = f"{api_prefix(API_VERSION)}/google-oauth"

# Stored credentials are encrypted at rest
CREDS_ROW = (encrypt_token(json.dumps({"token": "t"})),)

client = TestClient(
    app,
    headers={"Authorization": f"Bearer {create_access_token(1)}"},
    follow_redirects=False,
)


@pytest.fixture
def mock_db(monkeypatch):
    conn = MagicMock()
    cursor = MagicMock()

    conn.__enter__.return_value = conn
    conn.cursor.return_value.__enter__.return_value = cursor

    monkeypatch.setattr(oauth, "get_connection", lambda: conn)

    return cursor


@pytest.fixture
def mock_flow(monkeypatch):
    flow = MagicMock()
    flow.authorization_url.return_value = (
        "https://accounts.google.com/o/oauth2/auth?state=abc123",
        "abc123",
    )
    flow.code_verifier = "verifier-xyz"
    flow.credentials.to_json.return_value = json.dumps({"token": "t"})

    from_file = MagicMock(return_value=flow)
    monkeypatch.setattr(oauth.Flow, "from_client_secrets_file", from_file)

    return SimpleNamespace(flow=flow, from_file=from_file)


@pytest.fixture
def stored_creds(monkeypatch):
    creds = MagicMock()
    creds.valid = True
    creds.to_json.return_value = json.dumps({"token": "refreshed"})
    monkeypatch.setattr(
        oauth.Credentials, "from_authorized_user_info", MagicMock(return_value=creds)
    )
    return creds


def _callback(params):
    client.cookies.set(oauth.OAUTH_STATE_COOKIE, "abc123:verifier-xyz")
    try:
        return client.get(f"{PREFIX}/oauth2callback", params=params)
    finally:
        client.cookies.clear()


def test_routes_require_authentication():
    anonymous = TestClient(app, follow_redirects=False)

    assert anonymous.get(f"{PREFIX}/authorize").status_code == 401
    assert anonymous.get(f"{PREFIX}/oauth2callback").status_code == 401
    assert anonymous.get(f"{PREFIX}/authorized").status_code == 401
    assert anonymous.get(f"{PREFIX}/status").status_code == 401


def test_authorized_returns_confirmation_message():
    response = client.get(f"{PREFIX}/authorized")

    assert response.status_code == 200
    assert response.json() == {"message": "Google authorization has been given."}


def test_authorize_redirects_to_google_and_sets_state_cookie(mock_flow):
    response = client.get(f"{PREFIX}/authorize")

    assert response.status_code == 307
    assert response.headers["location"].startswith("https://accounts.google.com/")
    assert response.cookies[oauth.OAUTH_STATE_COOKIE] == "abc123:verifier-xyz"

    mock_flow.flow.authorization_url.assert_called_once_with(
        access_type="offline", prompt="consent"
    )
    # Google sends the advisor back to the v2 callback
    assert mock_flow.flow.redirect_uri == (
        f"{settings.api_url(API_VERSION)}/google-oauth/oauth2callback"
    )


def test_state_cookie_path_covers_the_callback(mock_flow):
    response = client.get(f"{PREFIX}/authorize")

    # Browsers only send a cookie to URLs under its path, so the path must
    # include /api/v2 or the callback never receives the state.
    set_cookie = response.headers["set-cookie"]
    assert f"Path={PREFIX}" in set_cookie
    assert f"{PREFIX}/oauth2callback".startswith(oauth.ROUTE_PATH)
    assert "HttpOnly" in set_cookie


def test_authorize_without_client_secrets_returns_503(monkeypatch):
    monkeypatch.setattr(
        oauth.Flow,
        "from_client_secrets_file",
        MagicMock(side_effect=FileNotFoundError),
    )

    response = client.get(f"{PREFIX}/authorize")

    assert response.status_code == 503


def test_callback_stores_credentials(mock_flow, mock_db):
    response = _callback({"code": "c0de", "state": "abc123"})

    assert response.status_code == 303
    assert response.headers["location"] == f"{PREFIX}/authorized"

    # The state cookie is cleared, on the same path it was set on
    set_cookie = response.headers["set-cookie"]
    assert f'{oauth.OAUTH_STATE_COOKIE}=""' in set_cookie
    assert f"Path={PREFIX}" in set_cookie

    kwargs = mock_flow.from_file.call_args.kwargs
    assert kwargs["state"] == "abc123"
    assert kwargs["code_verifier"] == "verifier-xyz"
    mock_flow.flow.fetch_token.assert_called_once_with(code="c0de")

    query, params = mock_db.execute.call_args.args
    assert "INSERT INTO google_oauth_credentials" in query
    advisor_id, stored = params
    assert advisor_id == 1
    # Tokens are stored encrypted, never as plain JSON
    assert '"token"' not in stored
    assert decrypt_token(stored) == json.dumps({"token": "t"})


def test_callback_rejects_mismatched_state(mock_flow, mock_db):
    response = _callback({"code": "c0de", "state": "forged"})

    assert response.status_code == 400
    mock_flow.flow.fetch_token.assert_not_called()
    mock_db.execute.assert_not_called()


def test_callback_rejects_missing_state_cookie(mock_flow, mock_db):
    response = client.get(
        f"{PREFIX}/oauth2callback", params={"code": "c0de", "state": "abc123"}
    )

    assert response.status_code == 400
    mock_db.execute.assert_not_called()


def test_callback_handles_denied_consent(mock_flow, mock_db):
    response = client.get(f"{PREFIX}/oauth2callback", params={"error": "access_denied"})

    assert response.status_code == 403
    mock_db.execute.assert_not_called()


def test_callback_handles_other_google_errors(mock_flow, mock_db):
    response = client.get(f"{PREFIX}/oauth2callback", params={"error": "server_error"})

    assert response.status_code == 400
    mock_db.execute.assert_not_called()


def test_callback_handles_token_exchange_failure(mock_flow, mock_db):
    mock_flow.flow.fetch_token.side_effect = Exception("invalid_grant")

    response = _callback({"code": "c0de", "state": "abc123"})

    assert response.status_code == 400
    mock_db.execute.assert_not_called()


def test_status_not_connected(mock_db):
    mock_db.fetchone.return_value = None

    response = client.get(f"{PREFIX}/status")

    assert response.status_code == 200
    assert response.json() == {"connected": False}


def test_status_connected(mock_db, stored_creds):
    mock_db.fetchone.return_value = CREDS_ROW

    response = client.get(f"{PREFIX}/status")

    assert response.json() == {"connected": True}
    _, params = mock_db.execute.call_args.args
    assert params == (1,)
    # The stored value is decrypted before Google's Credentials are built
    info, _ = oauth.Credentials.from_authorized_user_info.call_args.args
    assert info == {"token": "t"}


def test_credentials_encrypted_with_another_key_count_as_disconnected(mock_db):
    other_key = "b3RoZXIta2V5LWZvci10ZXN0aW5nLW9ubHktMzJieXQ="
    mock_db.fetchone.return_value = (
        encrypt_token(json.dumps({"token": "t"}), key=other_key),
    )

    response = client.get(f"{PREFIX}/status")

    assert response.json() == {"connected": False}


def test_get_valid_credentials_returns_valid_credentials(mock_db, stored_creds):
    mock_db.fetchone.return_value = CREDS_ROW

    assert oauth.get_valid_credentials(1) is stored_creds
    stored_creds.refresh.assert_not_called()


def test_get_valid_credentials_refreshes_and_saves_expired_credentials(
    mock_db, stored_creds
):
    mock_db.fetchone.return_value = CREDS_ROW
    stored_creds.valid = False

    assert oauth.get_valid_credentials(1) is stored_creds

    stored_creds.refresh.assert_called_once()
    query, params = mock_db.execute.call_args.args
    assert "INSERT INTO google_oauth_credentials" in query
    assert params[0] == 1
    assert decrypt_token(params[1]) == json.dumps({"token": "refreshed"})


def test_get_valid_credentials_without_connection_raises_409(mock_db):
    mock_db.fetchone.return_value = None

    with pytest.raises(oauth.HTTPException) as error:
        oauth.get_valid_credentials(1)

    assert error.value.status_code == 409
    assert error.value.detail == "Google account not connected."


def test_get_valid_credentials_with_revoked_token_raises_409(mock_db, stored_creds):
    mock_db.fetchone.return_value = CREDS_ROW
    stored_creds.valid = False
    stored_creds.refresh.side_effect = RefreshError("revoked")

    with pytest.raises(oauth.HTTPException) as error:
        oauth.get_valid_credentials(1)

    assert error.value.status_code == 409
    assert error.value.detail == "Google account must be reconnected."
