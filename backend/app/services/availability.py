# 50% or more AI-generated code
from __future__ import annotations

import calendar
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from uuid import uuid7
from zoneinfo import ZoneInfo

from app.dependencies.authentication import AuthPrincipal
from app.domain.entities import AvailabilityOverride, AvailabilityRule, MeetingType
from app.domain.exceptions import ResourceNotFoundError, ValidationDomainError
from app.domain.structs import BookableSlot, DailyAvailabilitySummary, TimeWindow
from app.domain.uow import AbstractUnitOfWork

DEFAULT_TIMEZONE = "America/Toronto"
DEFAULT_SCHEME_FROM = date(1970, 1, 1)
VACATION_REASON = "vacation"
BREAK_REASON = "break"
MAX_RANGE_DAYS = 93

Weekday = Literal[
    "sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"
]
WEEKDAYS: tuple[Weekday, ...] = (
    "sunday",
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
)

GroupType = Literal["default", "normal", "vacation"]


@dataclass(frozen=True, slots=True)
class SchemeBlockSpec:
    days: tuple[Weekday, ...]
    start_time: time
    end_time: time


@dataclass(frozen=True, slots=True)
class SchemeSpec:
    timezone: str
    blocks: tuple[SchemeBlockSpec, ...]


@dataclass(frozen=True, slots=True)
class AvailabilityGroupSummary:
    type: GroupType
    availability: tuple[tuple[float, float], ...]
    dates: tuple[date, ...]


def rules_for_date(
    rules: list[AvailabilityRule], day: date
) -> tuple[list[AvailabilityRule], bool]:
    """
    the weekly rules that apply on day, and whether they are the default scheme.
    rules without valid_until are the default scheme. dated rules (a month or week
    scheme) replace the default for every day in their range, and the shortest
    range wins so a week beats a month.
    """
    active = [
        rule
        for rule in rules
        if rule.is_active
        and rule.valid_from <= day
        and (rule.valid_until is None or day <= rule.valid_until)
    ]
    dated = [rule for rule in active if rule.valid_until is not None]
    if dated:
        # most specific range first; ties go to the earliest start
        def span(rule: AvailabilityRule) -> tuple[int, date]:
            assert rule.valid_until is not None
            return (rule.valid_until - rule.valid_from).days, rule.valid_from

        best = min(span(rule) for rule in dated)
        chosen = [rule for rule in dated if span(rule) == best]
    else:
        chosen = active

    pg_dow = (day.weekday() + 1) % 7
    return [rule for rule in chosen if rule.day_of_week == pg_dow], not dated


def _local_hours(instant: datetime, tz: ZoneInfo, day: date) -> float:
    local = instant.astimezone(tz)
    hours = local.hour + local.minute / 60
    if local.date() > day:
        hours += 24
    return round(hours, 2)


def group_availability(
    rules: list[AvailabilityRule],
    overrides: list[AvailabilityOverride],
    start: date,
    end: date,
    busy: list[TimeWindow] | None = None,
    *,
    fallback_timezone: str = DEFAULT_TIMEZONE,
) -> list[AvailabilityGroupSummary]:
    """Each date's free hours (minus busy time), grouped by type and hours."""
    default_rules = [r for r in rules if r.valid_until is None]
    fallback_tz = default_rules[0].timezone if default_rules else fallback_timezone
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
            rules=rules,
            overrides=overrides,
            start_date=day,
            end_date=day,
        )
        windows = [free for w in windows for free in w.subtract_many(busy or [])]
        hours = tuple(
            (_local_hours(w.start_at, tz, day), _local_hours(w.end_at, tz, day))
            for w in sorted(windows, key=lambda w: w.start_at)
        )
        groups.setdefault((kind, hours), []).append(day)
        day += timedelta(days=1)

    result = [
        AvailabilityGroupSummary(
            type=kind,
            availability=hours,
            dates=tuple(dates),
        )
        for (kind, hours), dates in groups.items()
    ]
    return sorted(result, key=lambda g: g.type != "default")


class AvailabilityDomainService:
    """
    Stateless service that computes booking times from
    advisor availability rules in their tz, applying overrides,
    and checking busy blocks.
    """

    @staticmethod
    def resolve_working_windows(
        *,
        rules: list[AvailabilityRule],
        overrides: list[AvailabilityOverride],
        start_date: date,
        end_date: date,
    ) -> list[TimeWindow]:
        """
        find the working hours for each day
        apply custom hours and remove blocked time ranges
        """

        # group overrides by date so we can find them faster
        overrides_by_date: dict[date, list[AvailabilityOverride]] = defaultdict(list)
        for override in overrides:
            overrides_by_date[override.override_date].append(override)

        working_windows: list[TimeWindow] = []
        current_date = start_date

        # go through every date in the requested range
        while current_date <= end_date:
            todays_overrides = overrides_by_date.get(current_date, [])

            # check if the whole day is blocked
            has_full_day_blackout = any(
                not ov.is_available and ov.custom_window is None
                for ov in todays_overrides
            )
            if has_full_day_blackout:
                current_date += timedelta(days=1)
                continue

            # collect custom working hours for today
            positive_overrides = [
                ov.custom_window
                for ov in todays_overrides
                if ov.is_available and ov.custom_window is not None
            ]

            # use custom hours if provided, otherwise follow the weekly rules
            if positive_overrides:
                daily_windows = positive_overrides
            else:  # follow weekly work hours
                daily_windows = []
                todays_rules, _ = rules_for_date(rules, current_date)
                for rule in todays_rules:
                    # combine todays calendar date with the rule's clock time
                    # convert to utc through TimeWindow so all ranges use the same timezone
                    tz = ZoneInfo(rule.timezone)
                    local_start = datetime.combine(
                        current_date, rule.start_time, tzinfo=tz
                    )
                    local_end = datetime.combine(current_date, rule.end_time, tzinfo=tz)
                    daily_windows.append(TimeWindow(local_start, local_end))

            # collect parts of the day that the advisor has blocked
            partial_blackouts = [
                ov.custom_window
                for ov in todays_overrides
                if not ov.is_available and ov.custom_window is not None
            ]

            # remove blocked times from each working window
            for win in daily_windows:
                working_windows.extend(win.subtract_many(partial_blackouts))

            current_date += timedelta(days=1)

        working_windows.sort(key=lambda w: (w.start_at, w.end_at))
        return working_windows

    @classmethod
    def compute_available_slots(
        cls,
        *,
        rules: list[AvailabilityRule],
        overrides: list[AvailabilityOverride],
        busy_windows: list[TimeWindow],
        meeting_type: MeetingType,
        start_date: date,
        end_date: date,
        now: datetime,
    ) -> list[BookableSlot]:
        """
        Computes exact bookable slots in UTC across [start_date, end_date].
        Guarantees:
          1. slot_window falls completely inside an active working_window.
          2. reserved_window (slot + before/after buffers) does NOT overlap any busy_window.
          3. slot_window.start_at respects minimum_notice_minutes and max_days_in_advance.
        """
        working_windows = cls.resolve_working_windows(
            rules=rules,
            overrides=overrides,
            start_date=start_date,
            end_date=end_date,
        )

        duration_delta = timedelta(minutes=meeting_type.duration_minutes)
        step_delta = timedelta(minutes=meeting_type.slot_interval_minutes)
        earliest_allowed = now + timedelta(minutes=meeting_type.minimum_notice_minutes)
        latest_allowed = now + timedelta(days=meeting_type.max_days_in_advance)
        # sort blocks so we can short-circuit overlap checks
        sorted_busy = sorted(busy_windows, key=lambda b: b.start_at)

        slots: list[BookableSlot] = []
        for work_win in working_windows:
            cursor = work_win.start_at

            # keep generating slots while the full meeting still fits
            while cursor + duration_delta <= work_win.end_at:
                if earliest_allowed <= cursor <= latest_allowed:
                    candidate_slot = TimeWindow(cursor, cursor + duration_delta)
                    candidate_reserved = meeting_type.buffers.expand(candidate_slot)

                    # check if slot bumps into any busy meeting
                    has_conflict = any(
                        candidate_reserved.overlaps(busy)
                        for busy in sorted_busy
                        if busy.end_at > candidate_reserved.start_at
                        and busy.start_at < candidate_reserved.end_at
                    )

                    if not has_conflict:
                        slots.append(
                            BookableSlot(
                                slot_window=candidate_slot,
                                reserved_window=candidate_reserved,
                            )
                        )
                cursor += step_delta
        slots.sort(key=lambda s: s.start_at)
        return slots

    @classmethod
    def compute_monthly_summary(
        cls,
        *,
        rules: list[AvailabilityRule],
        overrides: list[AvailabilityOverride],
        busy_windows: list[TimeWindow],
        meeting_type: MeetingType,
        year: int,
        month: int,
        viewer_timezone: str,
        now: datetime,
    ) -> list[DailyAvailabilitySummary]:
        """
        group available slots by date in the advisor's timezone
        return the slot count, earliest start and full slot list for each day
        """

        first_day = date(year, month, 1)
        last_day = date(year, month, calendar.monthrange(year, month)[1])

        bookable_slots = cls.compute_available_slots(
            rules=rules,
            overrides=overrides,
            busy_windows=busy_windows,
            meeting_type=meeting_type,
            start_date=first_day - timedelta(days=1),
            end_date=last_day + timedelta(days=1),
            now=now,
        )

        # convert slot times into the timezone used by the calendar viewer
        viewer_tz = ZoneInfo(viewer_timezone)
        slots_by_date: dict[date, list[BookableSlot]] = defaultdict(list)

        # group slots under their local calendar date
        for slot in bookable_slots:
            local_date = slot.start_at.astimezone(viewer_tz).date()
            if first_day <= local_date <= last_day:
                slots_by_date[local_date].append(slot)

        result: list[DailyAvailabilitySummary] = []
        day = first_day

        # build a summary for every day, even if no slots are available
        while day <= last_day:
            day_slots = tuple(slots_by_date.get(day, []))
            result.append(
                DailyAvailabilitySummary(
                    calendar_date=day,
                    total_available_slots=len(day_slots),
                    earliest_slot_start=day_slots[0].start_at if day_slots else None,
                    slots=day_slots,
                )
            )
            day += timedelta(days=1)

        return result


class AdvisorAvailabilityService:
    """Application service for authenticated advisors to manage their bookable hours."""

    def __init__(self, uow: AbstractUnitOfWork) -> None:
        self._uow = uow

    async def get_default_scheme(self, principal: AuthPrincipal) -> SchemeSpec:
        async with self._uow as uow:
            await self._set_context(uow, principal)
            rules = await uow.schedules.get_advisor_rules(
                principal.organization_id, principal.membership_id
            )
        default_rules = [r for r in rules if r.valid_until is None]
        if not default_rules:
            raise ResourceNotFoundError("No default scheme is set.")
        return self._rules_to_scheme(default_rules)

    async def set_default_scheme(
        self, principal: AuthPrincipal, *, scheme: SchemeSpec
    ) -> None:
        rules = self._build_rules(
            principal=principal,
            scheme=scheme,
            valid_from=DEFAULT_SCHEME_FROM,
            valid_until=None,
        )
        async with self._uow as uow:
            await self._set_context(uow, principal)
            await uow.schedules.replace_default_rules(
                principal.organization_id, principal.membership_id, rules
            )
            await uow.commit()

    async def set_month_scheme(
        self,
        principal: AuthPrincipal,
        *,
        month: str,
        scheme: SchemeSpec | None,
        now: datetime,
    ) -> None:
        start, end = self._month_range(month)
        await self._set_period(principal, start=start, end=end, scheme=scheme, now=now)

    async def clear_month_scheme(self, principal: AuthPrincipal, *, month: str) -> None:
        start, end = self._month_range(month)
        await self._clear_period(principal, start=start, end=end)

    async def set_week_scheme(
        self,
        principal: AuthPrincipal,
        *,
        week: date,
        scheme: SchemeSpec | None,
        now: datetime,
    ) -> None:
        start, end = self._week_range(week)
        await self._set_period(principal, start=start, end=end, scheme=scheme, now=now)

    async def clear_week_scheme(self, principal: AuthPrincipal, *, week: date) -> None:
        start, end = self._week_range(week)
        await self._clear_period(principal, start=start, end=end)

    async def set_day_schedule(
        self,
        principal: AuthPrincipal,
        *,
        day: date,
        timezone: str | None,
        windows: list[tuple[time, time]],
        now: datetime,
    ) -> None:
        async with self._uow as uow:
            await self._set_context(uow, principal)
            tz_name = timezone or await self._advisor_timezone(uow, principal)
            self._reject_past(day, now.astimezone(ZoneInfo(tz_name)).date())
            await uow.schedules.delete_day_overrides(
                principal.organization_id, principal.membership_id, day
            )
            if not windows:
                overrides = [
                    AvailabilityOverride(
                        id=uuid7(),
                        organization_id=principal.organization_id,
                        advisor_membership_id=principal.membership_id,
                        override_date=day,
                        is_available=False,
                        custom_window=None,
                        reason=VACATION_REASON,
                    )
                ]
            else:
                overrides = self._build_day_window_overrides(
                    principal=principal,
                    day=day,
                    timezone=tz_name,
                    windows=windows,
                    is_available=True,
                    reason=None,
                )
            await uow.schedules.add_overrides(overrides)
            await uow.commit()

    async def clear_day_schedule(self, principal: AuthPrincipal, *, day: date) -> None:
        async with self._uow as uow:
            await self._set_context(uow, principal)
            await uow.schedules.delete_day_overrides(
                principal.organization_id, principal.membership_id, day
            )
            await uow.commit()

    async def add_day_breaks(
        self,
        principal: AuthPrincipal,
        *,
        day: date,
        timezone: str,
        windows: list[tuple[time, time]],
        now: datetime,
    ) -> None:
        self._reject_past(day, now.astimezone(ZoneInfo(timezone)).date())
        overrides = self._build_day_window_overrides(
            principal=principal,
            day=day,
            timezone=timezone,
            windows=windows,
            is_available=False,
            reason=BREAK_REASON,
        )
        async with self._uow as uow:
            await self._set_context(uow, principal)
            await uow.schedules.add_overrides(overrides)
            await uow.commit()

    async def clear_day_breaks(self, principal: AuthPrincipal, *, day: date) -> None:
        async with self._uow as uow:
            await self._set_context(uow, principal)
            await uow.schedules.delete_day_overrides(
                principal.organization_id,
                principal.membership_id,
                day,
                reason=BREAK_REASON,
            )
            await uow.commit()

    async def get_availability(
        self,
        principal: AuthPrincipal,
        *,
        start: date,
        end: date,
        now: datetime,
    ) -> list[AvailabilityGroupSummary]:
        if end < start or (end - start).days >= MAX_RANGE_DAYS:
            raise ValidationDomainError(
                f"end must be on or after start, within {MAX_RANGE_DAYS} days."
            )
        search_window = TimeWindow(
            datetime.combine(start - timedelta(days=1), time.min, tzinfo=UTC),
            datetime.combine(end + timedelta(days=2), time.min, tzinfo=UTC),
        )
        async with self._uow as uow:
            await self._set_context(uow, principal)
            rules = await uow.schedules.get_advisor_rules(
                principal.organization_id, principal.membership_id
            )
            overrides = await uow.schedules.get_advisor_overrides(
                principal.organization_id, principal.membership_id, start, end
            )
            busy = await uow.schedules.get_opaque_busy_windows(
                principal.organization_id, principal.membership_id, search_window, now
            )
            fallback_tz = (
                DEFAULT_TIMEZONE
                if any(r.valid_until is None for r in rules)
                else await self._advisor_timezone(uow, principal)
            )
        return group_availability(
            rules, overrides, start, end, busy, fallback_timezone=fallback_tz
        )

    async def _set_period(
        self,
        principal: AuthPrincipal,
        *,
        start: date,
        end: date,
        scheme: SchemeSpec | None,
        now: datetime,
    ) -> None:
        async with self._uow as uow:
            await self._set_context(uow, principal)
            tz_name = (
                scheme.timezone
                if scheme is not None
                else await self._advisor_timezone(uow, principal)
            )
            self._reject_past(end, now.astimezone(ZoneInfo(tz_name)).date())
            reason = self._period_reason(start, end)
            await uow.schedules.delete_period_schedule(
                principal.organization_id,
                principal.membership_id,
                valid_from=start,
                valid_until=end,
                vacation_reason=reason,
            )
            if scheme is None:
                days = [
                    start + timedelta(days=i) for i in range((end - start).days + 1)
                ]
                await uow.schedules.add_overrides(
                    [
                        AvailabilityOverride(
                            id=uuid7(),
                            organization_id=principal.organization_id,
                            advisor_membership_id=principal.membership_id,
                            override_date=day,
                            is_available=False,
                            custom_window=None,
                            reason=reason,
                        )
                        for day in days
                    ]
                )
            else:
                rules = self._build_rules(
                    principal=principal,
                    scheme=scheme,
                    valid_from=start,
                    valid_until=end,
                )
                await uow.schedules.add_rules(rules)
            await uow.commit()

    async def _clear_period(
        self, principal: AuthPrincipal, *, start: date, end: date
    ) -> None:
        async with self._uow as uow:
            await self._set_context(uow, principal)
            await uow.schedules.delete_period_schedule(
                principal.organization_id,
                principal.membership_id,
                valid_from=start,
                valid_until=end,
                vacation_reason=self._period_reason(start, end),
            )
            await uow.commit()

    @staticmethod
    async def _set_context(uow: AbstractUnitOfWork, principal: AuthPrincipal) -> None:
        await uow.set_tenant_context(
            principal.organization_id,
            actor_id=principal.actor_id,
            actor_type=principal.actor_type,
        )

    @staticmethod
    async def _advisor_timezone(
        uow: AbstractUnitOfWork, principal: AuthPrincipal
    ) -> str:
        profile = await uow.advisors.get_by_membership_id(
            principal.organization_id, principal.membership_id
        )
        return profile.timezone if profile is not None else DEFAULT_TIMEZONE

    @staticmethod
    def _month_range(month: str) -> tuple[date, date]:
        try:
            first = datetime.strptime(month, "%Y-%m").date()
        except ValueError:
            raise ValidationDomainError("month must look like YYYY-MM.") from None
        last_day = calendar.monthrange(first.year, first.month)[1]
        return first, first.replace(day=last_day)

    @staticmethod
    def _week_range(day: date) -> tuple[date, date]:
        monday = day - timedelta(days=day.weekday())
        return monday, monday + timedelta(days=6)

    @staticmethod
    def _reject_past(end: date, today: date) -> None:
        if end < today:
            raise ValidationDomainError("That period has already ended.")

    @staticmethod
    def _period_reason(start: date, end: date) -> str:
        return f"{VACATION_REASON}:{start.isoformat()}:{end.isoformat()}"

    @staticmethod
    def _rules_to_scheme(rules: list[AvailabilityRule]) -> SchemeSpec:
        blocks: dict[tuple[time, time], list[Weekday]] = {}
        for rule in sorted(rules, key=lambda r: (r.start_time, r.day_of_week)):
            blocks.setdefault((rule.start_time, rule.end_time), []).append(
                WEEKDAYS[rule.day_of_week]
            )
        return SchemeSpec(
            timezone=rules[0].timezone,
            blocks=tuple(
                SchemeBlockSpec(days=tuple(days), start_time=start, end_time=end)
                for (start, end), days in blocks.items()
            ),
        )

    @staticmethod
    def _build_rules(
        *,
        principal: AuthPrincipal,
        scheme: SchemeSpec,
        valid_from: date,
        valid_until: date | None,
    ) -> list[AvailabilityRule]:
        return [
            AvailabilityRule(
                id=uuid7(),
                organization_id=principal.organization_id,
                advisor_membership_id=principal.membership_id,
                day_of_week=WEEKDAYS.index(day),
                start_time=block.start_time,
                end_time=block.end_time,
                timezone=scheme.timezone,
                is_active=True,
                valid_from=valid_from,
                valid_until=valid_until,
            )
            for block in scheme.blocks
            for day in block.days
        ]

    @staticmethod
    def _build_day_window_overrides(
        *,
        principal: AuthPrincipal,
        day: date,
        timezone: str,
        windows: list[tuple[time, time]],
        is_available: bool,
        reason: str | None,
    ) -> list[AvailabilityOverride]:
        tz = ZoneInfo(timezone)
        return [
            AvailabilityOverride(
                id=uuid7(),
                organization_id=principal.organization_id,
                advisor_membership_id=principal.membership_id,
                override_date=day,
                is_available=is_available,
                custom_window=TimeWindow(
                    datetime.combine(day, start_t, tzinfo=tz),
                    datetime.combine(day, end_t, tzinfo=tz),
                ),
                reason=reason,
            )
            for start_t, end_t in windows
        ]
