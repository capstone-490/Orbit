# 50% or more AI-generated code
from __future__ import annotations

import hmac
import os

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from fastapi.responses import RedirectResponse

from app.api.versions import APIVersion, api_prefix
from app.core.config import settings
from app.dependencies.authentication import AuthPrincipal, get_current_principal
from app.dependencies.uow import get_google_meet_service
from app.services.google_meet import GoogleMeetService

OAUTH_STATE_COOKIE = "google_oauth_state"
OAUTH_STATE_MAX_AGE = 600

router = APIRouter(
    prefix="/integrations/google",
    tags=["Google Meet Integration"],
)


def _cookie_path() -> str:
    return f"{api_prefix(APIVersion.V2)}{router.prefix}"


def _callback_uri() -> str:
    return f"{settings.api_url(APIVersion.V2)}{router.url_path_for('google_oauth2callback')}"


def _calendar_redirect_url() -> str:
    return f"{settings.FRONTEND_URL.rstrip('/')}/calendar?google=connected"


@router.get("/authorize")
async def google_authorize(
    _principal: AuthPrincipal = Depends(get_current_principal),
    service: GoogleMeetService = Depends(get_google_meet_service),
) -> RedirectResponse:
    auth_url, state, code_verifier = service.build_authorization_url(
        redirect_uri=_callback_uri()
    )
    response = RedirectResponse(auth_url)
    response.set_cookie(
        key=OAUTH_STATE_COOKIE,
        value=f"{state}:{code_verifier}",
        max_age=OAUTH_STATE_MAX_AGE,
        httponly=True,
        secure=os.environ.get("COOKIE_SECURE", "false").lower() == "true",
        samesite="lax",
        path=_cookie_path(),
    )
    return response


@router.get("/oauth2callback", name="google_oauth2callback")
async def google_oauth2callback(
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    oauth_state: str = Cookie(default="", alias=OAUTH_STATE_COOKIE),
    principal: AuthPrincipal = Depends(get_current_principal),
    service: GoogleMeetService = Depends(get_google_meet_service),
) -> RedirectResponse:
    stored_state, _, code_verifier = oauth_state.partition(":")
    if error == "access_denied":
        raise HTTPException(status_code=403, detail="Google authorization denied.")
    if error:
        raise HTTPException(status_code=400, detail="Google authorization failed.")
    if (
        not code
        or not state
        or not stored_state
        or not hmac.compare_digest(state, stored_state)
    ):
        raise HTTPException(status_code=400, detail="Invalid OAuth state.")
    await service.complete_oauth_callback(
        principal,
        code=code,
        state=state,
        code_verifier=code_verifier,
        redirect_uri=_callback_uri(),
    )
    response = RedirectResponse(_calendar_redirect_url(), status_code=303)
    response.delete_cookie(OAUTH_STATE_COOKIE, path=_cookie_path())
    return response


@router.get("/authorized", name="google_authorized")
async def google_authorized(
    _principal: AuthPrincipal = Depends(get_current_principal),
) -> dict[str, str]:
    return {"message": "Google authorization has been given."}


@router.get("/status")
async def google_connection_status(
    principal: AuthPrincipal = Depends(get_current_principal),
    service: GoogleMeetService = Depends(get_google_meet_service),
) -> dict[str, object]:
    st = await service.get_status(principal)
    return {
        "connected": st.connected,
        "status": st.status.value if st.status else None,
        "has_calendar": st.has_calendar,
    }


@router.post("/spaces", status_code=status.HTTP_201_CREATED)
async def create_google_meet_space(
    principal: AuthPrincipal = Depends(get_current_principal),
    service: GoogleMeetService = Depends(get_google_meet_service),
) -> dict[str, str | None]:
    space = await service.create_space(principal)
    return {
        "name": space.name,
        "meeting_uri": space.meeting_uri,
        "meeting_code": space.meeting_code,
    }


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def disconnect_google(
    principal: AuthPrincipal = Depends(get_current_principal),
    service: GoogleMeetService = Depends(get_google_meet_service),
) -> Response:
    await service.disconnect(principal)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
