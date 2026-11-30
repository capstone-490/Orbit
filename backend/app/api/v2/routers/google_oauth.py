# Below 50% AI-generated
"""Connecting an advisor's Google account (OAuth 2.0) and storing its tokens.

The Google Meet and Calendar routes in google_meet_integration.py use
get_valid_credentials() from here to act on the advisor's behalf.
"""

import json

from fastapi import APIRouter, Cookie, Depends, HTTPException
from fastapi.responses import RedirectResponse
from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow

from app.api.versions import APIVersion, api_prefix
from app.auth import get_current_advisor
from app.core.config import settings
from app.core.security.token_cipher import InvalidToken, decrypt_token, encrypt_token
from app.dependencies.db import get_connection
from app.observability.logging_config import get_logger

logger = get_logger("google_oauth")

API_VERSION = APIVersion.V2

# If modifying these scopes, every advisor must reconnect their Google account.
SCOPES = [
    "https://www.googleapis.com/auth/meetings.space.created",
    # Scheduled meetings are Calendar events with a Meet link attached. This
    # scope only covers calendars Orbit creates, so meetings go on a dedicated
    # secondary calendar and Orbit never sees the advisor's other events.
    "https://www.googleapis.com/auth/calendar.app.created",
]

OAUTH_STATE_COOKIE = "google_oauth_state"
OAUTH_STATE_MAX_AGE = 600


router = APIRouter(
    prefix="/google-oauth",
    tags=["Google OAuth"],
    dependencies=[Depends(get_current_advisor)],
)

# The full path these routes are served at, e.g. /api/v2/google-oauth. The
# router's own prefix doesn't include the /api/v2 it is mounted under.
ROUTE_PATH = f"{api_prefix(API_VERSION)}{router.prefix}"


@router.get("/authorize")
def authorize():
    flow = _build_flow()

    authorization_url, state = flow.authorization_url(
        # Offline access returns a refresh token so we can create meetings later
        # without re-prompting; prompt=consent guarantees one on reconnect too.
        access_type="offline",
        prompt="consent",
    )

    response = RedirectResponse(authorization_url)
    # The callback needs the state (CSRF check) and the PKCE code verifier
    # generated for this flow. The cookie path must cover the full URL of the
    # callback, or the browser won't send the cookie back to it.
    response.set_cookie(
        key=OAUTH_STATE_COOKIE,
        value=f"{state}:{flow.code_verifier}",
        max_age=OAUTH_STATE_MAX_AGE,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        path=ROUTE_PATH,
    )
    return response


@router.get("/oauth2callback")
def oauth2callback(
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    oauth_state: str = Cookie(default="", alias=OAUTH_STATE_COOKIE),
    advisor: dict[str, int] = Depends(get_current_advisor),
):
    stored_state, _, code_verifier = oauth_state.partition(":")

    if error == "access_denied":
        # The advisor cancelled on the consent screen
        raise HTTPException(status_code=403, detail="Google authorization denied.")
    if error:
        raise HTTPException(status_code=400, detail="Google authorization failed.")
    if not code or not state or not stored_state or state != stored_state:
        raise HTTPException(status_code=400, detail="Invalid OAuth state.")

    flow = _build_flow(state=state, code_verifier=code_verifier)
    try:
        flow.fetch_token(code=code)
    except Exception:
        # Usually an expired or already-used authorization code
        logger.exception("Google OAuth token exchange failed")
        raise HTTPException(
            status_code=400, detail="Google authorization failed."
        ) from None

    save_credentials(advisor["id"], flow.credentials)

    # Redirect so the one-time code leaves the address bar and a refresh
    # doesn't try to exchange it again.
    response = RedirectResponse(
        f"{api_prefix(API_VERSION)}{router.url_path_for('authorized')}",
        status_code=303,
    )
    response.delete_cookie(OAUTH_STATE_COOKIE, path=ROUTE_PATH)
    return response


@router.get("/authorized")
def authorized():
    return {"message": "Google authorization has been given."}


@router.get("/status")
def connection_status(advisor: dict[str, int] = Depends(get_current_advisor)):
    return {"connected": load_credentials(advisor["id"]) is not None}


def get_valid_credentials(advisor_id: int) -> Credentials:
    """The advisor's Google credentials, refreshed if needed.

    Raises 409 if the advisor hasn't connected Google or must reconnect.
    """
    creds = load_credentials(advisor_id)
    if creds is None:
        raise HTTPException(status_code=409, detail="Google account not connected.")

    if not creds.valid:
        try:
            creds.refresh(GoogleRequest())
        except RefreshError:
            # Refresh token was revoked or expired; the advisor must reconnect.
            raise HTTPException(
                status_code=409, detail="Google account must be reconnected."
            ) from None
        save_credentials(advisor_id, creds)

    return creds


def load_credentials(advisor_id: int) -> Credentials | None:
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT credentials FROM google_oauth_credentials WHERE advisor_id = %s",
            (advisor_id,),
        )
        row = cur.fetchone()

    if row is None:
        return None

    try:
        info = json.loads(decrypt_token(row[0]))
    except InvalidToken:
        # Encrypted with a different key (e.g. it was rotated); treat the
        # account as disconnected so the advisor reconnects and overwrites it.
        logger.warning("Stored Google credentials could not be decrypted")
        return None
    return Credentials.from_authorized_user_info(info, SCOPES)


def save_credentials(advisor_id: int, creds: Credentials) -> None:
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
                INSERT INTO google_oauth_credentials (advisor_id, credentials)
                VALUES (%s, %s)
                ON CONFLICT (advisor_id) DO UPDATE
                SET credentials = EXCLUDED.credentials, updated_at = NOW()
                """,
            (advisor_id, encrypt_token(creds.to_json())),
        )
        conn.commit()


def _build_flow(state: str | None = None, code_verifier: str | None = None) -> Flow:
    try:
        flow = Flow.from_client_secrets_file(
            settings.GOOGLE_CLIENT_SECRETS_FILE,
            scopes=SCOPES,
            state=state,
            code_verifier=code_verifier or None,
            autogenerate_code_verifier=code_verifier is None,
        )
    except FileNotFoundError:
        raise HTTPException(
            status_code=503, detail="Google integration is not configured."
        ) from None

    # Google redirects back to this backend's oauth2callback route. It must
    # exactly match an authorized redirect URI on the OAuth client in the Google
    # Cloud Console, and Google requires an absolute URI, hence the backend host.
    flow.redirect_uri = (
        f"{settings.api_url(API_VERSION)}{router.url_path_for('oauth2callback')}"
    )
    return flow
