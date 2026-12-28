# Below 50% AI-generated code
from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.v2.schemas.advisors import (
    AdvisorProfileResponse,
    AdvisorProfileUpdateRequest,
)
from app.dependencies.authentication import AuthPrincipal, get_current_principal
from app.dependencies.uow import get_advisor_service
from app.services.advisors import UNSET, AdvisorService

router = APIRouter(prefix="/advisors", tags=["Advisors"])

from datetime import datetime

from app.api.v2.schemas.advisors import AdvisorBookingLinkResponse
from app.dependencies.uow import get_clock


@router.get("/me", response_model=AdvisorProfileResponse)
async def get_my_advisor_profile(
    principal: AuthPrincipal = Depends(get_current_principal),
    service: AdvisorService = Depends(get_advisor_service),
) -> AdvisorProfileResponse:
    profile = await service.get_my_profile(principal)
    return AdvisorProfileResponse.model_validate(profile)


@router.get("/me/booking-links", response_model=list[AdvisorBookingLinkResponse])
async def list_my_booking_links(
    principal: AuthPrincipal = Depends(get_current_principal),
    service: AdvisorService = Depends(get_advisor_service),
    now: datetime = Depends(get_clock),
) -> list[AdvisorBookingLinkResponse]:
    links = await service.list_my_booking_links(principal, now=now)
    return [AdvisorBookingLinkResponse.model_validate(link) for link in links]


@router.patch("/me", response_model=AdvisorProfileResponse)
async def update_my_advisor_profile(
    payload: AdvisorProfileUpdateRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: AdvisorService = Depends(get_advisor_service),
) -> AdvisorProfileResponse:
    sent = payload.model_fields_set
    profile = await service.update_my_profile(
        principal,
        display_name=payload.display_name if "display_name" in sent else None,
        license_number=payload.license_number if "license_number" in sent else UNSET,
        jurisdictions=payload.jurisdictions if "jurisdictions" in sent else UNSET,
        timezone=payload.timezone if "timezone" in sent else None,
        booking_enabled=payload.booking_enabled if "booking_enabled" in sent else None,
    )
    return AdvisorProfileResponse.model_validate(profile)
