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

import calendar
from datetime import UTC, date, datetime, time, timedelta
from itertools import pairwise
from typing import Annotated, Any, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import TSTZRANGE
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v2.schemas.base import RequestSchema, validate_iana_timezone
from app.dependencies.advisor import get_current_membership
from app.dependencies.uow import get_clock, get_uow
from app.domain.entities import AvailabilityOverride, AvailabilityRule
from app.domain.structs import TimeWindow
from app.domain.uow import AbstractUnitOfWork
from app.infrastructure.repositories.helpers import _to_pg_tstzrange
from app.services.availability import AvailabilityDomainService, rules_for_date

router = APIRouter(prefix="/availability", tags=["Availability"])

DEFAULT_TIMEZONE = "America/New_York"
# availability_rules.valid_from is NOT NULL, so the default scheme gets a fixed
# date long in the past; it is recognised by valid_until being NULL.
DEFAULT_SCHEME_FROM = date(1970, 1, 1)
VACATION = "vacation"
BREAK = "break"
MAX_RANGE_DAYS = 93

Weekday = Literal[
    "sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"
]
# 0 = Sunday .. 6 = Saturday, the same as availability_rules.day_of_week
WEEKDAYS: tuple[Weekday, ...] = (
    "sunday",
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
)

Advisor = Annotated[dict[str, Any], Depends(get_current_membership)]
UnitOfWork = Annotated[AbstractUnitOfWork, Depends(get_uow)]
Today = Annotated[datetime, Depends(get_clock)]


# ---------------------------------------------------------------- schemas


class TimeRange(RequestSchema):
    start_time: time
    end_time: time

    @model_validator(mode="after")
    def check_order(self) -> TimeRange:
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time.")
        return self


class SchemeBlock(TimeRange):
    days: list[Weekday] = Field(min_length=1)


class Scheme(RequestSchema):
    """Weekly hours, e.g. weekdays 9-12 and 13-17."""

    timezone: str = DEFAULT_TIMEZONE
    blocks: list[SchemeBlock] = Field(min_length=1)

    _check_timezone = field_validator("timezone")(validate_iana_timezone)

    @model_validator(mode="after")
    def check_no_overlap(self) -> Scheme:
        for day in WEEKDAYS:
            _check_no_overlap([b for b in self.blocks if day in b.days])
        return self


class DaySchedule(RequestSchema):
    """Hours for one date. No windows means the day off."""

    timezone: str = DEFAULT_TIMEZONE
    windows: list[TimeRange] = Field(default_factory=list)

    _check_timezone = field_validator("timezone")(validate_iana_timezone)

    @model_validator(mode="after")
    def check_no_overlap(self) -> DaySchedule:
        _check_no_overlap(self.windows)
        return self


class Breaks(DaySchedule):
    """One-off breaks taken out of a day's hours, e.g. a 14:00-14:30 appointment."""

    windows: list[TimeRange] = Field(min_length=1)


class Preset(RequestSchema):
    """A pre-made scheme. Vacation means no availability."""

    preset: Literal["vacation"]


GroupType = Literal["default", "normal", "vacation"]


class AvailabilityGroup(BaseModel):
    type: GroupType
    # [[start, end], ...] in local decimal hours, e.g. [[9, 12], [12.5, 17]]
    availability: list[list[float]]
    dates: list[date]


def _check_no_overlap(ranges: list[Any]) -> None:
    ordered = sorted(ranges, key=lambda r: r.start_time)
    for earlier, later in pairwise(ordered):
        if later.start_time < earlier.end_time:
            raise ValueError("Time ranges on the same day must not overlap.")


# ---------------------------------------------------------------- routes


@router.get("/default", response_model=Scheme)
async def get_default_scheme(advisor: Advisor, uow: UnitOfWork) -> Scheme:
    async with uow:
        await uow.set_tenant_context(advisor["organization_id"])
        rules = await uow.schedules.get_advisor_rules(
            advisor["organization_id"], advisor["membership_id"]
        )

    default_rules = [r for r in rules if r.valid_until is None]
    if not default_rules:
        raise HTTPException(status_code=404, detail="No default scheme is set.")
    return _rules_to_scheme(default_rules)


@router.put("/default", status_code=status.HTTP_204_NO_CONTENT)
async def set_default_scheme(
    scheme: Scheme, advisor: Advisor, uow: UnitOfWork
) -> Response:
    async with uow:
        await uow.set_tenant_context(advisor["organization_id"])
        await _replace_rules(uow, advisor, None, scheme)
        await uow.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/months/{month}", status_code=status.HTTP_204_NO_CONTENT)
async def set_month_scheme(
    month: str, body: Scheme | Preset, advisor: Advisor, uow: UnitOfWork, now: Today
) -> Response:
    start, end = _month_range(month)
    await _set_period(uow, advisor, start, end, body, now.date())
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/months/{month}", status_code=status.HTTP_204_NO_CONTENT)
async def clear_month_scheme(month: str, advisor: Advisor, uow: UnitOfWork) -> Response:
    start, end = _month_range(month)
    await _clear_period(uow, advisor, start, end)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/weeks/{week}", status_code=status.HTTP_204_NO_CONTENT)
async def set_week_scheme(
    week: date, body: Scheme | Preset, advisor: Advisor, uow: UnitOfWork, now: Today
) -> Response:
    start, end = _week_range(week)
    await _set_period(uow, advisor, start, end, body, now.date())
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/weeks/{week}", status_code=status.HTTP_204_NO_CONTENT)
async def clear_week_scheme(week: date, advisor: Advisor, uow: UnitOfWork) -> Response:
    start, end = _week_range(week)
    await _clear_period(uow, advisor, start, end)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/days/{day}", status_code=status.HTTP_204_NO_CONTENT)
async def set_day_schedule(
    day: date,
    body: DaySchedule | Preset,
    advisor: Advisor,
    uow: UnitOfWork,
    now: Today,
) -> Response:
    _reject_past(day, now.date())
    async with uow:
        await uow.set_tenant_context(advisor["organization_id"])
        await _delete_day_overrides(uow, advisor, day)
        if isinstance(body, Preset) or not body.windows:
            await _insert_day_off(uow, advisor, [day], VACATION)
        else:
            await _insert_day_windows(uow, advisor, day, body)
        await uow.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/days/{day}", status_code=status.HTTP_204_NO_CONTENT)
async def clear_day_schedule(day: date, advisor: Advisor, uow: UnitOfWork) -> Response:
    async with uow:
        await uow.set_tenant_context(advisor["organization_id"])
        await _delete_day_overrides(uow, advisor, day)
        await uow.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/days/{day}/breaks", status_code=status.HTTP_204_NO_CONTENT)
async def add_day_breaks(
    day: date, body: Breaks, advisor: Advisor, uow: UnitOfWork, now: Today
) -> Response:
    """Block times on one date, keeping the rest of that day's hours."""
    _reject_past(day, now.date())
    async with uow:
        await uow.set_tenant_context(advisor["organization_id"])
        await _insert_day_windows(
            uow, advisor, day, body, is_available=False, reason=BREAK
        )
        await uow.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/days/{day}/breaks", status_code=status.HTTP_204_NO_CONTENT)
async def clear_day_breaks(day: date, advisor: Advisor, uow: UnitOfWork) -> Response:
    """Remove that date's breaks; any custom hours or day off stay."""
    async with uow:
        await uow.set_tenant_context(advisor["organization_id"])
        await _delete_day_overrides(uow, advisor, day, reason=BREAK)
        await uow.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("", response_model=list[AvailabilityGroup])
async def get_availability(
    start: Annotated[date, Query()],
    end: Annotated[date, Query()],
    advisor: Advisor,
    uow: UnitOfWork,
    now: Today,
) -> list[AvailabilityGroup]:
    if end < start or (end - start).days >= MAX_RANGE_DAYS:
        raise HTTPException(
            status_code=422,
            detail=f"end must be on or after start, within {MAX_RANGE_DAYS} days.",
        )
    # wide enough to cover the dates in any timezone
    search_window = TimeWindow(
        datetime.combine(start - timedelta(days=1), time.min, tzinfo=UTC),
        datetime.combine(end + timedelta(days=2), time.min, tzinfo=UTC),
    )
    async with uow:
        await uow.set_tenant_context(advisor["organization_id"])
        rules, overrides = await _load(uow, advisor, start, end)
        # booked time (confirmed or held bookings and busy meetings)
        busy = await uow.schedules.get_opaque_busy_windows(
            advisor["organization_id"], advisor["membership_id"], search_window, now
        )
    return group_availability(rules, overrides, start, end, busy)


# ---------------------------------------------------------------- grouping


def group_availability(
    rules: list[AvailabilityRule],
    overrides: list[AvailabilityOverride],
    start: date,
    end: date,
    busy: list[TimeWindow] | None = None,
) -> list[AvailabilityGroup]:
    """Each date's free hours (minus busy time), grouped by type and hours."""
    default_rules = [r for r in rules if r.valid_until is None]
    fallback_tz = default_rules[0].timezone if default_rules else DEFAULT_TIMEZONE

    groups: dict[tuple[GroupType, tuple[tuple[float, float], ...]], list[date]] = {}
    day = start
    while day <= end:
        todays_overrides = [o for o in overrides if o.override_date == day]
        todays_rules, is_default = rules_for_date(rules, day)
        tz = ZoneInfo(todays_rules[0].timezone if todays_rules else fallback_tz)

        kind: GroupType
        if any(
            not o.is_available and o.custom_window is None for o in todays_overrides
        ):
            kind = "vacation"
        elif todays_overrides or not is_default:
            kind = "normal"
        else:
            kind = "default"

        windows = AvailabilityDomainService.resolve_working_windows(
            rules=rules, overrides=overrides, start_date=day, end_date=day
        )
        windows = [free for w in windows for free in w.subtract_many(busy or [])]
        hours = tuple(
            (_local_hours(w.start_at, tz, day), _local_hours(w.end_at, tz, day))
            for w in sorted(windows, key=lambda w: w.start_at)
        )
        groups.setdefault((kind, hours), []).append(day)
        day += timedelta(days=1)

    result = [
        AvailabilityGroup(
            type=kind,
            availability=[list(pair) for pair in hours],
            dates=dates,
        )
        for (kind, hours), dates in groups.items()
    ]
    # the default first, the rest in order of their first date
    return sorted(result, key=lambda g: g.type != "default")


def _local_hours(instant: datetime, tz: ZoneInfo, day: date) -> float:
    local = instant.astimezone(tz)
    hours = local.hour + local.minute / 60
    if local.date() > day:  # a window ending at midnight
        hours += 24
    return round(hours, 2)


# ---------------------------------------------------------------- periods


def _month_range(month: str) -> tuple[date, date]:
    try:
        first = datetime.strptime(month, "%Y-%m").date()
    except ValueError:
        raise HTTPException(
            status_code=422, detail="month must look like YYYY-MM."
        ) from None
    last_day = calendar.monthrange(first.year, first.month)[1]
    return first, first.replace(day=last_day)


def _week_range(day: date) -> tuple[date, date]:
    monday = day - timedelta(days=day.weekday())
    return monday, monday + timedelta(days=6)


def _reject_past(end: date, today: date) -> None:
    if end < today:
        raise HTTPException(status_code=422, detail="That period has already ended.")


def _period_reason(start: date, end: date) -> str:
    # tags the vacation days a month or week created, so clearing the period
    # removes them without touching days the advisor set one at a time
    return f"{VACATION}:{start.isoformat()}:{end.isoformat()}"


async def _set_period(
    uow: AbstractUnitOfWork,
    advisor: dict[str, Any],
    start: date,
    end: date,
    body: Scheme | Preset,
    today: date,
) -> None:
    _reject_past(end, today)
    async with uow:
        await uow.set_tenant_context(advisor["organization_id"])
        await _delete_period(uow, advisor, start, end)
        if isinstance(body, Preset):
            days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
            await _insert_day_off(uow, advisor, days, _period_reason(start, end))
        else:
            await _replace_rules(uow, advisor, (start, end), body)
        await uow.commit()


async def _clear_period(
    uow: AbstractUnitOfWork, advisor: dict[str, Any], start: date, end: date
) -> None:
    async with uow:
        await uow.set_tenant_context(advisor["organization_id"])
        await _delete_period(uow, advisor, start, end)
        await uow.commit()


# ---------------------------------------------------------------- SQL
# Kept in this module to keep the change small; it can move into a repository.


def _session(uow: AbstractUnitOfWork) -> AsyncSession:
    session = getattr(uow, "_session", None)
    if session is None:
        raise RuntimeError("UnitOfWork session is not active.")
    return session


def _ids(advisor: dict[str, Any]) -> dict[str, UUID]:
    return {"org_id": advisor["organization_id"], "adv_id": advisor["membership_id"]}


async def _load(
    uow: AbstractUnitOfWork, advisor: dict[str, Any], start: date, end: date
) -> tuple[list[AvailabilityRule], list[AvailabilityOverride]]:
    org_id, adv_id = advisor["organization_id"], advisor["membership_id"]
    rules = await uow.schedules.get_advisor_rules(org_id, adv_id)
    overrides = await uow.schedules.get_advisor_overrides(org_id, adv_id, start, end)
    return rules, overrides


def _rules_to_scheme(rules: list[AvailabilityRule]) -> Scheme:
    blocks: dict[tuple[time, time], list[Weekday]] = {}
    for rule in sorted(rules, key=lambda r: (r.start_time, r.day_of_week)):
        blocks.setdefault((rule.start_time, rule.end_time), []).append(
            WEEKDAYS[rule.day_of_week]
        )
    return Scheme(
        timezone=rules[0].timezone,
        blocks=[
            SchemeBlock(days=days, start_time=start, end_time=end)
            for (start, end), days in blocks.items()
        ],
    )


async def _replace_rules(
    uow: AbstractUnitOfWork,
    advisor: dict[str, Any],
    period: tuple[date, date] | None,
    scheme: Scheme,
) -> None:
    """Replace the default scheme (period=None) or one period's scheme."""
    session = _session(uow)
    if period is None:
        await session.execute(
            text(
                "DELETE FROM availability_rules WHERE organization_id = :org_id "
                "AND advisor_membership_id = :adv_id AND valid_until IS NULL"
            ),
            _ids(advisor),
        )
    valid_from, valid_until = period or (DEFAULT_SCHEME_FROM, None)
    await session.execute(
        text(
            """
            INSERT INTO availability_rules (
                organization_id, advisor_membership_id, day_of_week,
                start_time, end_time, timezone, valid_from, valid_until
            ) VALUES (
                :org_id, :adv_id, :day_of_week,
                :start_time, :end_time, :timezone, :valid_from, :valid_until
            )
            """
        ),
        [
            {
                **_ids(advisor),
                "day_of_week": WEEKDAYS.index(day),
                "start_time": block.start_time,
                "end_time": block.end_time,
                "timezone": scheme.timezone,
                "valid_from": valid_from,
                "valid_until": valid_until,
            }
            for block in scheme.blocks
            for day in block.days
        ],
    )


async def _delete_period(
    uow: AbstractUnitOfWork, advisor: dict[str, Any], start: date, end: date
) -> None:
    session = _session(uow)
    params = {**_ids(advisor), "start": start, "end": end}
    await session.execute(
        text(
            "DELETE FROM availability_rules WHERE organization_id = :org_id "
            "AND advisor_membership_id = :adv_id "
            "AND valid_from = :start AND valid_until = :end"
        ),
        params,
    )
    await session.execute(
        text(
            "DELETE FROM availability_overrides WHERE organization_id = :org_id "
            "AND advisor_membership_id = :adv_id AND reason = :reason"
        ),
        {**_ids(advisor), "reason": _period_reason(start, end)},
    )


async def _delete_day_overrides(
    uow: AbstractUnitOfWork,
    advisor: dict[str, Any],
    day: date,
    reason: str | None = None,
) -> None:
    """Delete the date's overrides, or only those with the given reason."""
    await _session(uow).execute(
        text(
            "DELETE FROM availability_overrides WHERE organization_id = :org_id "
            "AND advisor_membership_id = :adv_id AND override_date = :day "
            "AND (CAST(:reason AS text) IS NULL OR reason = :reason)"
        ),
        {**_ids(advisor), "day": day, "reason": reason},
    )


async def _insert_day_off(
    uow: AbstractUnitOfWork, advisor: dict[str, Any], days: list[date], reason: str
) -> None:
    await _session(uow).execute(
        text(
            """
            INSERT INTO availability_overrides (
                organization_id, advisor_membership_id, override_date,
                is_available, reason
            ) VALUES (:org_id, :adv_id, :day, FALSE, :reason)
            """
        ),
        [{**_ids(advisor), "day": day, "reason": reason} for day in days],
    )


async def _insert_day_windows(
    uow: AbstractUnitOfWork,
    advisor: dict[str, Any],
    day: date,
    body: DaySchedule,
    *,
    is_available: bool = True,
    reason: str | None = None,
) -> None:
    """Insert custom hours (is_available) or breaks (not is_available) for a date."""
    tz = ZoneInfo(body.timezone)
    await _session(uow).execute(
        text(
            """
            INSERT INTO availability_overrides (
                organization_id, advisor_membership_id, override_date,
                is_available, custom_window, reason
            ) VALUES (:org_id, :adv_id, :day, :is_available, :window, :reason)
            """
        ).bindparams(bindparam("window", type_=TSTZRANGE)),
        [
            {
                **_ids(advisor),
                "day": day,
                "is_available": is_available,
                "reason": reason,
                "window": _to_pg_tstzrange(
                    TimeWindow(
                        datetime.combine(day, w.start_time, tzinfo=tz),
                        datetime.combine(day, w.end_time, tzinfo=tz),
                    )
                ),
            }
            for w in body.windows
        ],
    )
