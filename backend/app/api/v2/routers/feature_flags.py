# 50% or more AI-generated code
from __future__ import annotations

import os
import secrets
from typing import Literal

from fastapi import APIRouter, Cookie, Depends, Request, Response

from app.api.v2.schemas.base import ResponseSchema
from app.dependencies.authentication import AuthPrincipal, get_optional_principal
from app.dependencies.uow import get_uow
from app.domain.uow import AbstractUnitOfWork
from app.services.feature_flags import FeatureFlagService

AB_BUCKET_COOKIE_NAME = "orbit_ab_bucket"
AB_BUCKET_MAX_AGE_SECONDS = 60 * 60 * 24 * 180  # 180 days

router = APIRouter(prefix="/feature-flags", tags=["Feature Flags"])


class FeatureFlagsResponse(ResponseSchema):
    flags: dict[str, bool]
    variants: dict[str, Literal["A", "B"]]


class SingleFlagResponse(ResponseSchema):
    name: str
    enabled: bool
    variant: Literal["A", "B"]


def get_feature_flag_service(
    uow: AbstractUnitOfWork = Depends(get_uow),
) -> FeatureFlagService:
    return FeatureFlagService(uow)


def _resolve_subject_key(
    response: Response,
    principal: AuthPrincipal | None,
    bucket_cookie: str | None,
) -> str:
    """
    Resolves a stable bucketing key without ever returning it in the response body.
    Authenticated users bucket by identity_id (sticky across devices);
    anonymous visitors receive an opaque HttpOnly bucketing cookie.
    """
    if principal is not None:
        return f"identity:{principal.identity_id}"

    bucket_id = bucket_cookie
    if not bucket_id:
        bucket_id = secrets.token_urlsafe(16)
        response.set_cookie(
            key=AB_BUCKET_COOKIE_NAME,
            value=bucket_id,
            max_age=AB_BUCKET_MAX_AGE_SECONDS,
            httponly=True,
            secure=os.environ.get("COOKIE_SECURE", "false").lower() == "true",
            samesite="lax",
            path="/",
        )
    return f"anon:{bucket_id}"


@router.get("", response_model=FeatureFlagsResponse)
async def list_flags(
    response: Response,
    principal: AuthPrincipal | None = Depends(get_optional_principal),
    bucket_cookie: str | None = Cookie(default=None, alias=AB_BUCKET_COOKIE_NAME),
    service: FeatureFlagService = Depends(get_feature_flag_service),
) -> FeatureFlagsResponse:
    response.headers["Cache-Control"] = "private, no-store"
    subject_key = _resolve_subject_key(response, principal, bucket_cookie)
    evaluated = await service.evaluate_all(
        subject_key=subject_key,
        organization_id=principal.organization_id if principal else None,
        identity_id=principal.identity_id if principal else None,
    )
    return FeatureFlagsResponse(
        flags={name: ev.enabled for name, ev in evaluated.items()},
        variants={name: ev.variant for name, ev in evaluated.items()},
    )


@router.get("/{name}", response_model=SingleFlagResponse)
async def get_flag(
    name: str,
    request: Request,
    response: Response,
    principal: AuthPrincipal | None = Depends(get_optional_principal),
    bucket_cookie: str | None = Cookie(default=None, alias=AB_BUCKET_COOKIE_NAME),
    service: FeatureFlagService = Depends(get_feature_flag_service),
) -> SingleFlagResponse:
    response.headers["Cache-Control"] = "private, no-store"
    subject_key = _resolve_subject_key(response, principal, bucket_cookie)
    ev = await service.evaluate(
        name,
        subject_key=subject_key,
        organization_id=principal.organization_id if principal else None,
        identity_id=principal.identity_id if principal else None,
    )
    request.state.ab_variant = ev.variant
    return SingleFlagResponse(name=ev.name, enabled=ev.enabled, variant=ev.variant)
