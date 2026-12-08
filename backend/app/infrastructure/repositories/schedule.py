# 50% or more AI-generated code
from __future__ import annotations

import secrets
from datetime import date, datetime, timedelta
from uuid import UUID, uuid7
from zoneinfo import ZoneInfo

from sqlalchemy import and_, delete, func, insert, or_, select, union_all
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.domain.defaults import (
    DEFAULT_BOOKING_LINK_TTL_DAYS,
    DEFAULT_MEETING_TYPES,
    DEFAULT_WORKDAYS,
    DEFAULT_WORKING_BLOCKS,
)
from app.domain.entities import (
    AvailabilityOverride,
    AvailabilityRule,
    MeetingType,
    PublicBookingLink,
)
from app.domain.enums import BookingStatus, MeetingMode
from app.domain.repositories import AbstractScheduleRepository
from app.domain.structs import BufferConfig, TimeWindow
from app.infrastructure.repositories.helpers import (
    BaseSqlAlchemyRepository,
    _from_pg_tstzrange,
    _to_pg_tstzrange,
)
from app.infrastructure.tables import advisor_profiles_table as ap
from app.infrastructure.tables import availability_overrides_table as ao
from app.infrastructure.tables import availability_rules_table as ar
from app.infrastructure.tables import bookings_table as b
from app.infrastructure.tables import identities_table as i
from app.infrastructure.tables import meeting_types_table as mt
from app.infrastructure.tables import meetings_table as m
from app.infrastructure.tables import memberships_table as mem
from app.infrastructure.tables import organizations_table as o
from app.infrastructure.tables import public_booking_links_table as pbl
from app.infrastructure.tables import subscriptions_table as s


class SqlAlchemyScheduleRepository(
    BaseSqlAlchemyRepository, AbstractScheduleRepository
):
    async def get_active_booking_link(
        self, public_token: str, now: datetime
    ) -> tuple[PublicBookingLink, MeetingType, str] | None:
        stmt = (
            select(
                pbl.c.id.label("link_id"),
                pbl.c.organization_id,
                pbl.c.subscription_id,
                pbl.c.organizer_membership_id,
                pbl.c.advisor_membership_id,
                pbl.c.meeting_type_id,
                pbl.c.public_token,
                pbl.c.title.label("link_title"),
                pbl.c.is_active.label("link_active"),
                pbl.c.expires_at,
                pbl.c.hold_ttl_seconds,
                mt.c.slug,
                mt.c.title.label("mt_title"),
                mt.c.description.label("mt_description"),
                mt.c.duration_minutes,
                mt.c.slot_interval_minutes,
                mt.c.buffer_before_minutes,
                mt.c.buffer_after_minutes,
                mt.c.minimum_notice_minutes,
                mt.c.max_days_in_advance,
                mt.c.meeting_mode,
                mt.c.pre_meeting_agent_id,
                mt.c.is_active.label("mt_active"),
                func.coalesce(ap.c.display_name, "Financial Advisor").label(
                    "advisor_display_name"
                ),
            )
            .join(o, and_(o.c.id == pbl.c.organization_id, o.c.status == "active"))
            .join(
                s,
                and_(
                    s.c.organization_id == pbl.c.organization_id,
                    s.c.id == pbl.c.subscription_id,
                    s.c.status == "active",
                ),
            )
            .join(
                mem,
                and_(
                    mem.c.organization_id == pbl.c.organization_id,
                    mem.c.id == pbl.c.advisor_membership_id,
                    mem.c.status == "active",
                ),
            )
            .join(i, and_(i.c.id == mem.c.identity_id, i.c.status == "active"))
            .join(
                ap,
                and_(
                    ap.c.organization_id == pbl.c.organization_id,
                    ap.c.membership_id == pbl.c.advisor_membership_id,
                    ap.c.booking_enabled.is_(True),
                ),
            )
            .join(
                mt,
                and_(
                    mt.c.organization_id == pbl.c.organization_id,
                    mt.c.subscription_id == pbl.c.subscription_id,
                    mt.c.id == pbl.c.meeting_type_id,
                    mt.c.is_active.is_(True),
                ),
            )
            .where(
                pbl.c.public_token == public_token,
                pbl.c.is_active.is_(True),
                pbl.c.expires_at > now,
            )
        )
        row = await self._first(stmt)
        if row is None:
            return None

        booking_link = PublicBookingLink(
            id=row["link_id"],
            organization_id=row["organization_id"],
            subscription_id=row["subscription_id"],
            organizer_membership_id=row["organizer_membership_id"],
            advisor_membership_id=row["advisor_membership_id"],
            meeting_type_id=row["meeting_type_id"],
            public_token=row["public_token"],
            title=row["link_title"],
            is_active=row["link_active"],
            expires_at=row["expires_at"],
            hold_ttl_seconds=row["hold_ttl_seconds"],
        )
        meeting_type = MeetingType(
            id=row["meeting_type_id"],
            organization_id=row["organization_id"],
            subscription_id=row["subscription_id"],
            advisor_membership_id=row["advisor_membership_id"],
            slug=row["slug"],
            title=row["mt_title"],
            description=row["mt_description"],
            duration_minutes=row["duration_minutes"],
            slot_interval_minutes=row["slot_interval_minutes"],
            buffers=BufferConfig(
                before_minutes=row["buffer_before_minutes"],
                after_minutes=row["buffer_after_minutes"],
            ),
            minimum_notice_minutes=row["minimum_notice_minutes"],
            max_days_in_advance=row["max_days_in_advance"],
            meeting_mode=MeetingMode(row["meeting_mode"]),
            pre_meeting_agent_id=row["pre_meeting_agent_id"],
            is_active=row["mt_active"],
        )
        return booking_link, meeting_type, str(row["advisor_display_name"])

    async def get_advisor_rules(
        self, organization_id: UUID, advisor_membership_id: UUID
    ) -> list[AvailabilityRule]:
        stmt = (
            select(ar)
            .where(
                ar.c.organization_id == organization_id,
                ar.c.advisor_membership_id == advisor_membership_id,
                ar.c.is_active.is_(True),
            )
            .order_by(ar.c.day_of_week.asc(), ar.c.start_time.asc())
        )
        return [
            AvailabilityRule(
                id=row["id"],
                organization_id=row["organization_id"],
                advisor_membership_id=row["advisor_membership_id"],
                day_of_week=row["day_of_week"],
                start_time=row["start_time"],
                end_time=row["end_time"],
                timezone=row["timezone"],
                is_active=row["is_active"],
                valid_from=row["valid_from"],
                valid_until=row["valid_until"],
            )
            for row in await self._all(stmt)
        ]

    async def get_advisor_overrides(
        self,
        organization_id: UUID,
        advisor_membership_id: UUID,
        start_date: date,
        end_date: date,
    ) -> list[AvailabilityOverride]:
        stmt = select(ao).where(
            ao.c.organization_id == organization_id,
            ao.c.advisor_membership_id == advisor_membership_id,
            ao.c.override_date.between(start_date, end_date),
        )
        return [
            AvailabilityOverride(
                id=row["id"],
                organization_id=row["organization_id"],
                advisor_membership_id=row["advisor_membership_id"],
                override_date=row["override_date"],
                is_available=row["is_available"],
                custom_window=(
                    _from_pg_tstzrange(row["custom_window"])
                    if row["custom_window"] is not None
                    else None
                ),
                reason=row["reason"],
            )
            for row in await self._all(stmt)
        ]

    async def get_opaque_busy_windows(
        self,
        organization_id: UUID,
        advisor_membership_id: UUID,
        search_window: TimeWindow,
        now: datetime,
        exclude_booking_id: UUID | None = None,
    ) -> list[TimeWindow]:
        """
        PRIVACY BOUNDARY: Selects ONLY reserved_range and scheduled_range timestamps.
        Private meeting titles, agendas, and client IDs are never touched.
        """
        pg_search_window = _to_pg_tstzrange(search_window)

        booking_busy = select(b.c.reserved_range.label("busy_range")).where(
            b.c.organization_id == organization_id,
            b.c.advisor_membership_id == advisor_membership_id,
            b.c.reserved_range.overlaps(pg_search_window),
            or_(
                b.c.status == BookingStatus.CONFIRMED.value,
                and_(
                    b.c.status == BookingStatus.HELD.value,
                    b.c.hold_expires_at > now,
                ),
            ),
        )

        meeting_busy = select(m.c.scheduled_range.label("busy_range")).where(
            m.c.organization_id == organization_id,
            m.c.advisor_membership_id == advisor_membership_id,
            m.c.completion_status.in_(("scheduled", "rescheduled")),
            m.c.is_busy.is_(True),
            m.c.deleted_at.is_(None),
            m.c.scheduled_range.overlaps(pg_search_window),
        )

        if exclude_booking_id is not None:
            booking_busy = booking_busy.where(b.c.id != exclude_booking_id)
            excluded_meeting_id = (
                select(b.c.internal_meeting_id)
                .where(
                    b.c.organization_id == organization_id,
                    b.c.id == exclude_booking_id,
                )
                .scalar_subquery()
            )
            meeting_busy = meeting_busy.where(
                m.c.id.is_distinct_from(excluded_meeting_id)
            )

        rows = await self._all(union_all(booking_busy, meeting_busy))
        return [
            _from_pg_tstzrange(row["busy_range"])
            for row in rows
            if row["busy_range"] is not None
        ]

    async def ensure_advisor_defaults(
        self,
        *,
        organization_id: UUID,
        subscription_id: UUID,
        advisor_membership_id: UUID,
        display_name: str,
        timezone: str,
        now: datetime,
        token_prefix: str | None = None,
    ) -> list[str]:
        """Idempotently provision default meeting types, booking links, and weekday rules."""
        tokens: list[str] = []
        expires_at = now + timedelta(days=DEFAULT_BOOKING_LINK_TTL_DAYS)

        # 1. Default meeting types + active public booking links
        for spec in DEFAULT_MEETING_TYPES:
            slug = spec["slug"]
            stmt = (
                pg_insert(mt)
                .values(
                    id=uuid7(),
                    organization_id=organization_id,
                    subscription_id=subscription_id,
                    advisor_membership_id=advisor_membership_id,
                    **spec,
                )
                .on_conflict_do_nothing(
                    index_elements=[
                        mt.c.organization_id,
                        mt.c.advisor_membership_id,
                        mt.c.slug,
                    ]
                )
                .returning(mt.c.id)
            )
            mt_id = (await self._session.execute(stmt)).scalar_one_or_none()
            if mt_id is None:
                mt_id = (
                    await self._session.execute(
                        select(mt.c.id).where(
                            mt.c.organization_id == organization_id,
                            mt.c.advisor_membership_id == advisor_membership_id,
                            mt.c.slug == slug,
                        )
                    )
                ).scalar_one()

            existing_token = (
                await self._session.execute(
                    select(pbl.c.public_token)
                    .where(
                        pbl.c.organization_id == organization_id,
                        pbl.c.subscription_id == subscription_id,
                        pbl.c.advisor_membership_id == advisor_membership_id,
                        pbl.c.meeting_type_id == mt_id,
                        pbl.c.is_active.is_(True),
                    )
                    .limit(1)
                )
            ).scalar_one_or_none()

            if existing_token is not None:
                tokens.append(str(existing_token))
                continue

            public_token = (
                f"{token_prefix}-{slug}"
                if token_prefix
                else f"{slug}-{secrets.token_urlsafe(12)}"
            )
            await self._session.execute(
                insert(pbl).values(
                    id=uuid7(),
                    organization_id=organization_id,
                    subscription_id=subscription_id,
                    organizer_membership_id=advisor_membership_id,
                    advisor_membership_id=advisor_membership_id,
                    meeting_type_id=mt_id,
                    public_token=public_token,
                    title=f"{spec['title']} — {display_name}",
                    is_active=True,
                    expires_at=expires_at,
                )
            )
            tokens.append(public_token)

        # 2. Recurring Mon-Fri working windows (09:00-12:00 & 13:00-17:00) only if none exist
        existing_rules = (
            await self._session.execute(
                select(func.count())
                .select_from(ar)
                .where(
                    ar.c.organization_id == organization_id,
                    ar.c.advisor_membership_id == advisor_membership_id,
                )
            )
        ).scalar_one()

        if existing_rules == 0:
            local_today = now.astimezone(ZoneInfo(timezone)).date()
            await self._session.execute(
                insert(ar),
                [
                    {
                        "id": uuid7(),
                        "organization_id": organization_id,
                        "advisor_membership_id": advisor_membership_id,
                        "day_of_week": dow,
                        "start_time": start_t,
                        "end_time": end_t,
                        "timezone": timezone,
                        "is_active": True,
                        "valid_from": local_today,
                        "valid_until": None,
                    }
                    for dow in DEFAULT_WORKDAYS
                    for start_t, end_t in DEFAULT_WORKING_BLOCKS
                ],
            )

        return tokens

    async def replace_default_rules(
        self,
        organization_id: UUID,
        advisor_membership_id: UUID,
        rules: list[AvailabilityRule],
    ) -> None:
        await self._session.execute(
            delete(ar).where(
                ar.c.organization_id == organization_id,
                ar.c.advisor_membership_id == advisor_membership_id,
                ar.c.valid_until.is_(None),
            )
        )
        await self.add_rules(rules)

    async def delete_period_schedule(
        self,
        organization_id: UUID,
        advisor_membership_id: UUID,
        *,
        valid_from: date,
        valid_until: date,
        vacation_reason: str,
    ) -> None:
        await self._session.execute(
            delete(ar).where(
                ar.c.organization_id == organization_id,
                ar.c.advisor_membership_id == advisor_membership_id,
                ar.c.valid_from == valid_from,
                ar.c.valid_until == valid_until,
            )
        )
        await self._session.execute(
            delete(ao).where(
                ao.c.organization_id == organization_id,
                ao.c.advisor_membership_id == advisor_membership_id,
                ao.c.reason == vacation_reason,
            )
        )

    async def add_rules(self, rules: list[AvailabilityRule]) -> None:
        if not rules:
            return
        await self._session.execute(
            insert(ar),
            [
                {
                    "id": rule.id,
                    "organization_id": rule.organization_id,
                    "advisor_membership_id": rule.advisor_membership_id,
                    "day_of_week": rule.day_of_week,
                    "start_time": rule.start_time,
                    "end_time": rule.end_time,
                    "timezone": rule.timezone,
                    "is_active": rule.is_active,
                    "valid_from": rule.valid_from,
                    "valid_until": rule.valid_until,
                }
                for rule in rules
            ],
        )

    async def delete_day_overrides(
        self,
        organization_id: UUID,
        advisor_membership_id: UUID,
        override_date: date,
        *,
        reason: str | None = None,
    ) -> None:
        stmt = delete(ao).where(
            ao.c.organization_id == organization_id,
            ao.c.advisor_membership_id == advisor_membership_id,
            ao.c.override_date == override_date,
        )
        if reason is not None:
            stmt = stmt.where(ao.c.reason == reason)
        await self._session.execute(stmt)

    async def add_overrides(self, overrides: list[AvailabilityOverride]) -> None:
        if not overrides:
            return
        await self._session.execute(
            insert(ao),
            [
                {
                    "id": ov.id,
                    "organization_id": ov.organization_id,
                    "advisor_membership_id": ov.advisor_membership_id,
                    "override_date": ov.override_date,
                    "is_available": ov.is_available,
                    "custom_window": (
                        _to_pg_tstzrange(ov.custom_window)
                        if ov.custom_window is not None
                        else None
                    ),
                    "reason": ov.reason,
                }
                for ov in overrides
            ],
        )
