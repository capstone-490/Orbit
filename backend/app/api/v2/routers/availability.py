# 50% or more AI-generated code
"""Routes for advisors to set when they can be booked.

Schemes are stored in the existing availability tables:
- the default scheme is availability_rules rows with no valid_until,
- a month or week scheme is availability_rules rows dated to that period,
- a single day (custom hours, a day off, vacation or one-off breaks) is
  availability_overrides rows.

rules_for_date() in app/services/availability.py decides which one applies:
day > week > month > default.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.v2.schemas.availability import (
    AvailabilityGroupResponse,
    BreaksRequest,
    DayScheduleRequest,
    PresetRequest,
    SchemeRequest,
    SchemeResponse,
)
from app.dependencies.authentication import AuthPrincipal, get_current_principal
from app.dependencies.uow import get_advisor_availability_service, get_clock
from app.services.availability import (
    AdvisorAvailabilityService,
    SchemeBlockSpec,
    SchemeSpec,
)

router = APIRouter(prefix="/availability", tags=["Availability"])


def _to_scheme_spec(payload: SchemeRequest) -> SchemeSpec:
    return SchemeSpec(
        timezone=payload.timezone,
        blocks=tuple(
            SchemeBlockSpec(
                days=tuple(b.days),
                start_time=b.start_time,
                end_time=b.end_time,
            )
            for b in payload.blocks
        ),
    )


@router.get("/default", response_model=SchemeResponse)
async def get_default_scheme(
    principal: AuthPrincipal = Depends(get_current_principal),
    service: AdvisorAvailabilityService = Depends(get_advisor_availability_service),
) -> SchemeResponse:
    scheme = await service.get_default_scheme(principal)
    return SchemeResponse.model_validate(scheme)


@router.put("/default", status_code=status.HTTP_204_NO_CONTENT)
async def set_default_scheme(
    payload: SchemeRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: AdvisorAvailabilityService = Depends(get_advisor_availability_service),
) -> Response:
    await service.set_default_scheme(principal, scheme=_to_scheme_spec(payload))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/months/{month}", status_code=status.HTTP_204_NO_CONTENT)
async def set_month_scheme(
    month: str,
    body: SchemeRequest | PresetRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: AdvisorAvailabilityService = Depends(get_advisor_availability_service),
    now: datetime = Depends(get_clock),
) -> Response:
    scheme = None if isinstance(body, PresetRequest) else _to_scheme_spec(body)
    await service.set_month_scheme(principal, month=month, scheme=scheme, now=now)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/months/{month}", status_code=status.HTTP_204_NO_CONTENT)
async def clear_month_scheme(
    month: str,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: AdvisorAvailabilityService = Depends(get_advisor_availability_service),
) -> Response:
    await service.clear_month_scheme(principal, month=month)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/weeks/{week}", status_code=status.HTTP_204_NO_CONTENT)
async def set_week_scheme(
    week: date,
    body: SchemeRequest | PresetRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: AdvisorAvailabilityService = Depends(get_advisor_availability_service),
    now: datetime = Depends(get_clock),
) -> Response:
    scheme = None if isinstance(body, PresetRequest) else _to_scheme_spec(body)
    await service.set_week_scheme(principal, week=week, scheme=scheme, now=now)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/weeks/{week}", status_code=status.HTTP_204_NO_CONTENT)
async def clear_week_scheme(
    week: date,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: AdvisorAvailabilityService = Depends(get_advisor_availability_service),
) -> Response:
    await service.clear_week_scheme(principal, week=week)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/days/{day}", status_code=status.HTTP_204_NO_CONTENT)
async def set_day_schedule(
    day: date,
    body: DayScheduleRequest | PresetRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: AdvisorAvailabilityService = Depends(get_advisor_availability_service),
    now: datetime = Depends(get_clock),
) -> Response:
    if isinstance(body, PresetRequest):
        timezone = None
        windows: list[tuple] = []
    else:
        timezone = body.timezone
        windows = [(w.start_time, w.end_time) for w in body.windows]
    await service.set_day_schedule(
        principal, day=day, timezone=timezone, windows=windows, now=now
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/days/{day}", status_code=status.HTTP_204_NO_CONTENT)
async def clear_day_schedule(
    day: date,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: AdvisorAvailabilityService = Depends(get_advisor_availability_service),
) -> Response:
    await service.clear_day_schedule(principal, day=day)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/days/{day}/breaks", status_code=status.HTTP_204_NO_CONTENT)
async def add_day_breaks(
    day: date,
    body: BreaksRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: AdvisorAvailabilityService = Depends(get_advisor_availability_service),
    now: datetime = Depends(get_clock),
) -> Response:
    await service.add_day_breaks(
        principal,
        day=day,
        timezone=body.timezone,
        windows=[(w.start_time, w.end_time) for w in body.windows],
        now=now,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/days/{day}/breaks", status_code=status.HTTP_204_NO_CONTENT)
async def clear_day_breaks(
    day: date,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: AdvisorAvailabilityService = Depends(get_advisor_availability_service),
) -> Response:
    await service.clear_day_breaks(principal, day=day)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("", response_model=list[AvailabilityGroupResponse])
async def get_availability(
    start: Annotated[date, Query()],
    end: Annotated[date, Query()],
    principal: AuthPrincipal = Depends(get_current_principal),
    service: AdvisorAvailabilityService = Depends(get_advisor_availability_service),
    now: datetime = Depends(get_clock),
) -> list[AvailabilityGroupResponse]:
    groups = await service.get_availability(principal, start=start, end=end, now=now)
    return [AvailabilityGroupResponse.model_validate(g) for g in groups]
