# 50% or more AI-generated code
from __future__ import annotations

import os
from datetime import datetime

from fastapi import APIRouter, Cookie, Depends, Query, Response, status

from app.api.v2.schemas.auth import (
    AdvisorRegisterRequest,
    AdvisorSessionResponse,
    ForgotPasswordRequest,
    LoginRequest,
    LoginResponse,
    MessageResponse,
    ResetPasswordRequest,
)
from app.core.config import settings
from app.dependencies.authentication import (
    TOKEN_LIFETIME_SECONDS,
    AuthPrincipal,
    get_current_principal,
)
from app.dependencies.uow import get_auth_service, get_clock
from app.domain.exceptions import AuthenticationError
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])

GENERIC_FORGOT_MESSAGE = (
    "If an account exists for that email, a password reset link has been sent."
)


def _cookie_secure() -> bool:
    return os.environ.get("COOKIE_SECURE", "false").lower() == "true"


def _set_v2_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.V2_SESSION_COOKIE_NAME,
        value=token,
        max_age=TOKEN_LIFETIME_SECONDS,
        httponly=True,
        secure=_cookie_secure(),
        samesite="lax",
        path="/",
    )


@router.post(
    "/register",
    response_model=AdvisorSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register_advisor(
    payload: AdvisorRegisterRequest,
    service: AuthService = Depends(get_auth_service),
) -> AdvisorSessionResponse:
    record = await service.register_advisor(
        display_name=payload.display_name,
        email=str(payload.email),
        password=payload.password,
        organization_name=payload.organization_name,
        timezone=payload.timezone,
    )
    return AdvisorSessionResponse.model_validate(record)


@router.post("/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> LoginResponse:
    result = await service.login(email=str(payload.email), password=payload.password)
    _set_v2_cookie(response, result.access_token)
    return LoginResponse(
        expires_in=TOKEN_LIFETIME_SECONDS,
        advisor=AdvisorSessionResponse.model_validate(result.session),
    )


@router.post("/bridge", response_model=LoginResponse)
async def bridge_v1_session(
    response: Response,
    v1_token: str | None = Cookie(default=None, alias=settings.V1_SESSION_COOKIE_NAME),
    service: AuthService = Depends(get_auth_service),
) -> LoginResponse:
    """
    Exchanges a valid, signed v1 HttpOnly session cookie for a v2 session cookie
    without user intervention. Never trusts client-supplied identifiers.
    """
    if not v1_token:
        raise AuthenticationError("No legacy session available to bridge.")

    # Verify the v1 JWT using your existing v1 token decoder and extract email.
    # Replace `decode_v1_advisor_email` with your v1 auth module's verifier.
    from app.api.v1.auth_bridge import decode_v1_advisor_email

    verified_email = await decode_v1_advisor_email(v1_token)
    if not verified_email:
        raise AuthenticationError("Legacy session is invalid or expired.")

    result = await service.issue_session_for_verified_email(verified_email)
    _set_v2_cookie(response, result.access_token)
    return LoginResponse(
        expires_in=TOKEN_LIFETIME_SECONDS,
        advisor=AdvisorSessionResponse.model_validate(result.session),
    )


@router.get("/me", response_model=AdvisorSessionResponse)
async def current_session(
    principal: AuthPrincipal = Depends(get_current_principal),
    service: AuthService = Depends(get_auth_service),
) -> AdvisorSessionResponse:
    record = await service.get_me(principal)
    return AdvisorSessionResponse.model_validate(record)


@router.post("/logout", response_model=MessageResponse)
async def logout(response: Response) -> MessageResponse:
    response.delete_cookie(settings.V2_SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(settings.V1_SESSION_COOKIE_NAME, path="/")
    return MessageResponse(message="Signed out.")


@router.post("/forgot-password", response_model=MessageResponse)
async def forgot_password(
    payload: ForgotPasswordRequest,
    service: AuthService = Depends(get_auth_service),
    now: datetime = Depends(get_clock),
) -> MessageResponse:
    await service.forgot_password(email=str(payload.email), now=now)
    return MessageResponse(message=GENERIC_FORGOT_MESSAGE)


@router.get("/reset-password/validate", response_model=MessageResponse)
async def validate_reset_token(
    token: str = Query(..., min_length=20, max_length=256),
    service: AuthService = Depends(get_auth_service),
    now: datetime = Depends(get_clock),
) -> MessageResponse:
    await service.validate_reset_token(raw_token=token, now=now)
    return MessageResponse(message="Token is valid.")


@router.post("/reset-password", response_model=MessageResponse)
async def reset_password(
    payload: ResetPasswordRequest,
    service: AuthService = Depends(get_auth_service),
    now: datetime = Depends(get_clock),
) -> MessageResponse:
    await service.reset_password(
        raw_token=payload.token, new_password=payload.password, now=now
    )
    return MessageResponse(message="Your password has been reset. You can now sign in.")
