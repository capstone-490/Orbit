# Below 50% AI-generated
from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
from unittest.mock import MagicMock
from uuid import UUID, uuid7

import pytest
from sqlalchemy import insert, select, update
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.entities import Booking
from app.domain.enums import BookingStatus, MeetingMode
from app.domain.exceptions import SlotOverlapConflictError
from app.domain.structs import TimeWindow
from app.infrastructure.repositories.helpers import _is_exclusion_violation
from app.infrastructure.tables import (
    advisor_profiles_table,
    availability_overrides_table,
    availability_rules_table,
    clients_table,
    identities_table,
    meeting_reminders_table,
    meeting_types_table,
    meetings_table,
    memberships_table,
    organizations_table,
    public_booking_links_table,
    public_prospects_table,
    subscriptions_table,
)
from scripts import meeting_reminder_worker
from tests.conftest import IsolatedTestUnitOfWork


@pytest.fixture
async def seeded_tenant(
    session_factory: async_sessionmaker[AsyncSession],
) -> dict[str, object]:
    """Seeds an org, default subscription, advisor profile, 30m meeting type (5m/10m buffers), and link."""
    org_id, sub_id, identity_id = uuid7(), uuid7(), uuid7()
    advisor_id, mt_id, link_id = uuid7(), uuid7(), uuid7()
    now = datetime.now(tz=UTC)
    public_token = f"tok_{uuid7().hex}"

    async with IsolatedTestUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(None, bypass_rls=True, actor_type="platform")
        await uow.session.execute(
            insert(identities_table).values(
                id=identity_id,
                issuer="https://auth.example.com",
                subject=f"sub_{identity_id}",
                email="advisor@example.com",
                status="active",
            )
        )
        await uow.session.execute(
            insert(organizations_table).values(
                id=org_id,
                name="Acme Wealth",
                owner_identity_id=identity_id,
                status="active",
            )
        )

        await uow.set_tenant_context(
            org_id, actor_id=advisor_id, actor_type="membership"
        )
        await uow.session.execute(
            insert(subscriptions_table).values(
                id=sub_id,
                organization_id=org_id,
                name="Default Portfolio",
                purpose="default",
                is_default=True,
                status="active",
            )
        )
        await uow.session.execute(
            insert(memberships_table).values(
                id=advisor_id,
                organization_id=org_id,
                identity_id=identity_id,
                status="active",
            )
        )
        await uow.session.execute(
            insert(advisor_profiles_table).values(
                id=uuid7(),
                organization_id=org_id,
                membership_id=advisor_id,
                display_name="Jane Doe, CFA",
                timezone="America/New_York",
                booking_enabled=True,
            )
        )
        await uow.session.execute(
            insert(meeting_types_table).values(
                id=mt_id,
                organization_id=org_id,
                subscription_id=sub_id,
                advisor_membership_id=advisor_id,
                slug="intro-30",
                title="30-Min Intro Call",
                duration_minutes=30,
                slot_interval_minutes=15,
                buffer_before_minutes=5,
                buffer_after_minutes=10,
                minimum_notice_minutes=60,
                max_days_in_advance=60,
                meeting_mode="video",
                is_active=True,
            )
        )
        await uow.session.execute(
            insert(public_booking_links_table).values(
                id=link_id,
                organization_id=org_id,
                subscription_id=sub_id,
                organizer_membership_id=advisor_id,
                advisor_membership_id=advisor_id,
                meeting_type_id=mt_id,
                public_token=public_token,
                title="Book with Jane",
                is_active=True,
                hold_ttl_seconds=300,
                expires_at=now + timedelta(days=30),
            )
        )
        await uow.commit()

    return {
        "org_id": org_id,
        "sub_id": sub_id,
        "advisor_id": advisor_id,
        "mt_id": mt_id,
        "link_id": link_id,
        "public_token": public_token,
        "now": now,
    }


def _slot_at(
    now: datetime, *, days: int, hour: int = 10, minutes: int = 30
) -> TimeWindow:
    start = (now + timedelta(days=days)).replace(
        hour=hour, minute=0, second=0, microsecond=0
    )
    return TimeWindow(start, start + timedelta(minutes=minutes))


async def _add_hold(
    session_factory: async_sessionmaker[AsyncSession],
    tenant: dict[str, object],
    slot: TimeWindow,
    *,
    idem_key: str | None = None,
    expired: bool = False,
) -> Booking:
    now: datetime = tenant["now"]  # type: ignore[assignment]
    org_id: UUID = tenant["org_id"]  # type: ignore[assignment]
    public_token: str = tenant["public_token"]  # type: ignore[assignment]

    async with IsolatedTestUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(org_id)
        resolved = await uow.schedules.get_active_booking_link(public_token, now)
        assert resolved is not None
        link, mt, _ = resolved
        hold = Booking.create_hold(
            booking_link=link,
            meeting_type=mt,
            slot_window=slot,
            prospect_timezone="UTC",
            idempotency_key=idem_key or f"idem-{uuid7()}",
            now=now,
        )
        if expired:
            hold.hold_expires_at = datetime.now(tz=UTC) - timedelta(minutes=2)
        await uow.bookings.add(hold)
        await uow.commit()
        return hold


async def _insert_internal_meeting(
    session_factory: async_sessionmaker[AsyncSession],
    tenant: dict[str, object],
    slot: TimeWindow,
    *,
    title: str = "Internal Meeting",
    client_id: UUID | None = None,
    agenda: str | None = None,
    meeting_mode: str = "video",
    is_busy: bool = True,
) -> UUID:
    meeting_id = uuid7()
    org_id: UUID = tenant["org_id"]  # type: ignore[assignment]
    sub_id: UUID = tenant["sub_id"]  # type: ignore[assignment]
    advisor_id: UUID = tenant["advisor_id"]  # type: ignore[assignment]

    async with IsolatedTestUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(org_id)
        await uow.session.execute(
            insert(meetings_table).values(
                id=meeting_id,
                organization_id=org_id,
                subscription_id=sub_id,
                advisor_membership_id=advisor_id,
                client_id=client_id,
                title=title,
                agenda=agenda,
                meeting_mode=meeting_mode,
                is_busy=is_busy,
                organizer_membership_id=advisor_id,
                scheduled_range=Range(slot.start_at, slot.end_at, bounds="[)"),
                completion_status="scheduled",
            )
        )
        await uow.commit()
    return meeting_id


# =============================================================================
# Basic Schedule & Link Resolution
# =============================================================================
async def test_schedule_reads_link_rules_overrides_and_busy_windows(
    session_factory: async_sessionmaker[AsyncSession],
    seeded_tenant: dict[str, object],
) -> None:
    now: datetime = seeded_tenant["now"]  # type: ignore[assignment]
    org_id: UUID = seeded_tenant["org_id"]  # type: ignore[assignment]
    advisor_id: UUID = seeded_tenant["advisor_id"]  # type: ignore[assignment]
    token: str = seeded_tenant["public_token"]  # type: ignore[assignment]

    day_closed = (now + timedelta(days=7)).date()
    day_custom = (now + timedelta(days=8)).date()
    custom_win = TimeWindow(
        datetime.combine(day_custom, time(10, 0), tzinfo=UTC),
        datetime.combine(day_custom, time(14, 0), tzinfo=UTC),
    )

    # Seed rules (active Mon/Wed + inactive Tue) and overrides (closed + custom + out-of-range)
    async with IsolatedTestUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(org_id)
        await uow.session.execute(
            insert(availability_rules_table),
            [
                {
                    "id": uuid7(),
                    "organization_id": org_id,
                    "advisor_membership_id": advisor_id,
                    "day_of_week": 3,
                    "start_time": time(13, 0),
                    "end_time": time(17, 0),
                    "timezone": "America/New_York",
                    "is_active": True,
                    "valid_from": now.date(),
                },
                {
                    "id": uuid7(),
                    "organization_id": org_id,
                    "advisor_membership_id": advisor_id,
                    "day_of_week": 1,
                    "start_time": time(9, 0),
                    "end_time": time(12, 0),
                    "timezone": "America/New_York",
                    "is_active": True,
                    "valid_from": now.date(),
                },
                {
                    "id": uuid7(),
                    "organization_id": org_id,
                    "advisor_membership_id": advisor_id,
                    "day_of_week": 2,
                    "start_time": time(9, 0),
                    "end_time": time(17, 0),
                    "timezone": "America/New_York",
                    "is_active": False,
                    "valid_from": now.date(),
                },
            ],
        )
        await uow.session.execute(
            insert(availability_overrides_table),
            [
                {
                    "id": uuid7(),
                    "organization_id": org_id,
                    "advisor_membership_id": advisor_id,
                    "override_date": day_closed,
                    "is_available": False,
                    "custom_window": None,
                    "reason": "Holiday",
                },
                {
                    "id": uuid7(),
                    "organization_id": org_id,
                    "advisor_membership_id": advisor_id,
                    "override_date": day_custom,
                    "is_available": True,
                    "custom_window": Range(
                        custom_win.start_at, custom_win.end_at, bounds="[)"
                    ),
                    "reason": "Special Hours",
                },
                {
                    "id": uuid7(),
                    "organization_id": org_id,
                    "advisor_membership_id": advisor_id,
                    "override_date": (now + timedelta(days=20)).date(),
                    "is_available": False,
                    "custom_window": None,
                    "reason": "Outside Range",
                },
            ],
        )
        await uow.commit()

    # Seed 1 active hold, 1 expired hold, 1 busy meeting, 1 non-busy reminder
    active_hold = await _add_hold(
        session_factory, seeded_tenant, _slot_at(now, days=7, hour=9)
    )
    await _add_hold(
        session_factory, seeded_tenant, _slot_at(now, days=7, hour=11), expired=True
    )
    busy_slot = _slot_at(now, days=7, hour=13)
    await _insert_internal_meeting(
        session_factory, seeded_tenant, busy_slot, is_busy=True
    )
    await _insert_internal_meeting(
        session_factory, seeded_tenant, _slot_at(now, days=7, hour=15), is_busy=False
    )

    async with IsolatedTestUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(org_id)

        # Link resolution: valid, unknown, expired
        resolved = await uow.schedules.get_active_booking_link(token, now)
        assert resolved is not None
        link, mt, advisor_name = resolved
        assert (link.public_token, mt.slug, mt.meeting_mode, advisor_name) == (
            token,
            "intro-30",
            MeetingMode.VIDEO,
            "Jane Doe, CFA",
        )
        assert await uow.schedules.get_active_booking_link("tok_missing", now) is None
        assert (
            await uow.schedules.get_active_booking_link(token, now + timedelta(days=31))
            is None
        )

        # Active rules sorted by (day_of_week, start_time)
        rules = await uow.schedules.get_advisor_rules(org_id, advisor_id)
        assert [r.day_of_week for r in rules] == [1, 3]

        # Date-bounded overrides
        overrides = await uow.schedules.get_advisor_overrides(
            org_id, advisor_id, start_date=day_closed, end_date=day_custom
        )
        by_date = {o.override_date: o for o in overrides}
        assert len(by_date) == 2
        assert by_date[day_closed].is_available is False
        assert by_date[day_custom].custom_window == custom_win

        # Busy windows include only active hold + busy meeting, and respect exclude_booking_id
        search = TimeWindow(
            active_hold.slot_window.start_at - timedelta(hours=1),
            busy_slot.end_at + timedelta(hours=4),
        )
        busy = await uow.schedules.get_opaque_busy_windows(
            org_id, advisor_id, search, now
        )
        assert set(busy) == {active_hold.reserved_window, busy_slot}

        excluded = await uow.schedules.get_opaque_busy_windows(
            org_id, advisor_id, search, now, exclude_booking_id=active_hold.id
        )
        assert excluded == [busy_slot]


# =============================================================================
# Full Booking Lifecycle: Hold > Confirm > Reschedule > Cancel
# =============================================================================
async def test_booking_full_lifecycle_persists_and_syncs_internal_meeting(
    session_factory: async_sessionmaker[AsyncSession],
    seeded_tenant: dict[str, object],
) -> None:
    now: datetime = seeded_tenant["now"]  # type: ignore[assignment]
    org_id: UUID = seeded_tenant["org_id"]  # type: ignore[assignment]
    sub_id: UUID = seeded_tenant["sub_id"]  # type: ignore[assignment]
    advisor_id: UUID = seeded_tenant["advisor_id"]  # type: ignore[assignment]
    token: str = seeded_tenant["public_token"]  # type: ignore[assignment]

    initial_slot = _slot_at(now, days=2, hour=10)
    rescheduled_slot = _slot_at(now, days=2, hour=12)
    cancel_hash = f"hash_{uuid7().hex}"

    # Hold + idempotent prospect/client upsert + confirm + internal meeting
    async with IsolatedTestUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(org_id)
        resolved = await uow.schedules.get_active_booking_link(token, now)
        assert resolved is not None
        link, mt, _ = resolved

        booking = Booking.create_hold(
            booking_link=link,
            meeting_type=mt,
            slot_window=initial_slot,
            prospect_timezone="America/New_York",
            idempotency_key=f"idem-{uuid7()}",
            now=now,
        )
        await uow.bookings.add(booking)

        p1, c1 = await uow.bookings.upsert_prospect_and_provision_client(
            organization_id=org_id,
            subscription_id=sub_id,
            advisor_membership_id=advisor_id,
            email="  Alex.Prospect@Example.com ",
            full_name="Alex Prospect",
            phone=None,
            company_name=None,
        )
        # Re-upserting with different case enriches in place instead of duplicating
        p2, c2 = await uow.bookings.upsert_prospect_and_provision_client(
            organization_id=org_id,
            subscription_id=sub_id,
            advisor_membership_id=advisor_id,
            email="alex.prospect@example.com",
            full_name="Alex Prospect",
            phone="+15145550199",
            company_name="Prospect Holdings",
        )
        assert (p1, c1) == (p2, c2)

        booking.client_id = c1
        booking.meeting_topic = "Retirement Rollover"
        booking.prospect_notes = "401k consolidation"
        meeting_id = await uow.bookings.create_internal_meeting(
            booking=booking,
            meeting_type=mt,
            prospect_full_name="Alex Prospect",
            prospect_email="alex.prospect@example.com",
            now=now,
        )
        booking.confirm(
            prospect_id=p1,
            client_id=c1,
            internal_meeting_id=meeting_id,
            cancel_token_hash=cancel_hash,
            meeting_topic="Retirement Rollover",
            prospect_notes="401k consolidation",
            now=now + timedelta(seconds=30),
        )
        await uow.bookings.save(booking)
        await uow.commit()

    # Verify confirmed booking, prospect link, and active busy internal meeting
    async with IsolatedTestUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(org_id)
        saved = await uow.bookings.get_by_cancel_token_hash(
            cancel_hash, for_update=True
        )
        assert saved is not None
        assert saved.status == BookingStatus.CONFIRMED
        assert saved.internal_meeting_id == meeting_id

        prospect = (
            (
                await uow.session.execute(
                    select(
                        public_prospects_table.c.email,
                        public_prospects_table.c.phone,
                        public_prospects_table.c.linked_client_id,
                    ).where(public_prospects_table.c.id == p1)
                )
            )
            .mappings()
            .one()
        )
        assert prospect["email"] == "alex.prospect@example.com"
        assert prospect["phone"] == "+15145550199"
        assert prospect["linked_client_id"] == c1

        meeting = (
            (
                await uow.session.execute(
                    select(
                        meetings_table.c.completion_status,
                        meetings_table.c.is_busy,
                        meetings_table.c.agenda,
                        meetings_table.c.duration_minutes,
                        meetings_table.c.scheduled_at,
                    ).where(meetings_table.c.id == meeting_id)
                )
            )
            .mappings()
            .one()
        )
        assert meeting["completion_status"] == "scheduled"
        assert meeting["is_busy"] is True
        assert meeting["agenda"] == "Retirement Rollover"
        assert meeting["duration_minutes"] == 30
        assert meeting["scheduled_at"] == initial_slot.start_at

        # Reschedule booking + internal meeting
        saved.reschedule(
            new_slot_window=rescheduled_slot,
            meeting_type=mt,
            now=now + timedelta(minutes=1),
        )
        await uow.bookings.update_internal_meeting_schedule(
            organization_id=org_id,
            subscription_id=sub_id,
            internal_meeting_id=meeting_id,
            new_slot=rescheduled_slot,
        )
        await uow.bookings.save(saved)
        await uow.commit()

    # Cancel booking + internal meeting and verify busy window is freed
    async with IsolatedTestUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(org_id)
        saved = await uow.bookings.get_by_id(
            org_id, sub_id, booking.id, for_update=True
        )
        assert saved is not None
        assert saved.slot_window == rescheduled_slot
        saved.cancel(reason="Client cancelled", now=now + timedelta(minutes=2))
        await uow.bookings.save(saved)
        await uow.bookings.cancel_internal_meeting(
            organization_id=org_id,
            subscription_id=sub_id,
            internal_meeting_id=meeting_id,
        )
        await uow.commit()

    async with IsolatedTestUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(org_id)
        meeting_status = (
            (
                await uow.session.execute(
                    select(
                        meetings_table.c.completion_status,
                        meetings_table.c.is_busy,
                    ).where(meetings_table.c.id == meeting_id)
                )
            )
            .mappings()
            .one()
        )
        assert meeting_status["completion_status"] == "cancelled"
        assert meeting_status["is_busy"] is False

        busy = await uow.schedules.get_opaque_busy_windows(
            org_id,
            advisor_id,
            TimeWindow(
                initial_slot.start_at - timedelta(hours=1),
                rescheduled_slot.end_at + timedelta(hours=1),
            ),
            now + timedelta(minutes=3),
        )
        assert busy == []


# =============================================================================
# Edge Cases: Buffers, JIT Eviction, Cross-Table Triggers
# =============================================================================
async def test_gist_exclusion_and_cross_table_triggers_enforce_buffers(
    session_factory: async_sessionmaker[AsyncSession],
    seeded_tenant: dict[str, object],
) -> None:
    now: datetime = seeded_tenant["now"]  # type: ignore[assignment]
    base_slot = _slot_at(now, days=3, hour=14)
    adjacent_slot = TimeWindow(
        base_slot.end_at, base_slot.end_at + timedelta(minutes=30)
    )

    # Booking at 14:00-14:30 reserves [13:55, 14:40); adjacent 14:30-15:00 collides on buffer
    await _add_hold(session_factory, seeded_tenant, base_slot)
    with pytest.raises(SlotOverlapConflictError):
        await _add_hold(session_factory, seeded_tenant, adjacent_slot)

    # Inverse trigger: inserting a busy internal meeting over the buffer fails with 23P01
    with pytest.raises(DBAPIError) as exc_info:
        await _insert_internal_meeting(session_factory, seeded_tenant, adjacent_slot)
    assert _is_exclusion_violation(exc_info.value) is True

    # Forward trigger: a busy internal meeting blocks an overlapping public hold
    meeting_slot = _slot_at(now, days=5, hour=16)
    await _insert_internal_meeting(session_factory, seeded_tenant, meeting_slot)
    with pytest.raises(SlotOverlapConflictError):
        await _add_hold(session_factory, seeded_tenant, meeting_slot)


async def test_jit_triggers_evict_expired_holds_for_both_bookings_and_meetings(
    session_factory: async_sessionmaker[AsyncSession],
    seeded_tenant: dict[str, object],
) -> None:
    now: datetime = seeded_tenant["now"]  # type: ignore[assignment]
    org_id: UUID = seeded_tenant["org_id"]  # type: ignore[assignment]
    sub_id: UUID = seeded_tenant["sub_id"]  # type: ignore[assignment]

    # Case A: new booking hold evicts an expired hold on the same slot
    slot_a = _slot_at(now, days=4, hour=15)
    stale_a = await _add_hold(session_factory, seeded_tenant, slot_a, expired=True)
    fresh_a = await _add_hold(session_factory, seeded_tenant, slot_a)

    # Case B: new busy internal meeting evicts an expired hold on the same slot
    slot_b = _slot_at(now, days=4, hour=17)
    stale_b = await _add_hold(session_factory, seeded_tenant, slot_b, expired=True)
    await _insert_internal_meeting(session_factory, seeded_tenant, slot_b)

    async with IsolatedTestUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(org_id)
        evicted_a = await uow.bookings.get_by_id(org_id, sub_id, stale_a.id)
        active_a = await uow.bookings.get_by_id(org_id, sub_id, fresh_a.id)
        evicted_b = await uow.bookings.get_by_id(org_id, sub_id, stale_b.id)

        assert evicted_a is not None and evicted_a.status == BookingStatus.EXPIRED
        assert evicted_a.version == stale_a.version + 1
        assert active_a is not None and active_a.status == BookingStatus.HELD
        assert evicted_b is not None and evicted_b.status == BookingStatus.EXPIRED


# =============================================================================
# Failure Cases: Idempotency Duplicate & Cross-Tenant RLS Isolation
# =============================================================================
async def test_duplicate_idempotency_key_raises_integrity_error(
    session_factory: async_sessionmaker[AsyncSession],
    seeded_tenant: dict[str, object],
) -> None:
    now: datetime = seeded_tenant["now"]  # type: ignore[assignment]
    org_id: UUID = seeded_tenant["org_id"]  # type: ignore[assignment]
    idem_key = f"idem-dup-{uuid7()}"

    hold = await _add_hold(
        session_factory, seeded_tenant, _slot_at(now, days=2, hour=9), idem_key=idem_key
    )
    async with IsolatedTestUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(org_id)
        found = await uow.bookings.get_by_idempotency_key(org_id, idem_key)
        assert found is not None and found.id == hold.id

    with pytest.raises(IntegrityError):
        await _add_hold(
            session_factory,
            seeded_tenant,
            _slot_at(now, days=2, hour=11),
            idem_key=idem_key,
        )


async def test_rls_blocks_cross_tenant_read_write_and_allows_bypass(
    session_factory: async_sessionmaker[AsyncSession],
    seeded_tenant: dict[str, object],
) -> None:
    now: datetime = seeded_tenant["now"]  # type: ignore[assignment]
    org_a: UUID = seeded_tenant["org_id"]  # type: ignore[assignment]
    sub_a: UUID = seeded_tenant["sub_id"]  # type: ignore[assignment]
    org_b = uuid7()

    booking_a = await _add_hold(
        session_factory, seeded_tenant, _slot_at(now, days=10, hour=14)
    )

    # Tenant B cannot read, update, or forge-insert into Tenant A
    async with IsolatedTestUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(org_b)
        assert await uow.bookings.get_by_id(org_a, sub_a, booking_a.id) is None

        booking_a.meeting_topic = "Unauthorized Edit"
        await uow.bookings.save(booking_a)
        await uow.commit()

    async with IsolatedTestUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(org_b)
        forged = Booking(
            id=uuid7(),
            organization_id=org_a,
            subscription_id=sub_a,
            advisor_membership_id=booking_a.advisor_membership_id,
            booking_link_id=booking_a.booking_link_id,
            meeting_type_id=booking_a.meeting_type_id,
            status=BookingStatus.HELD,
            slot_window=_slot_at(now, days=10, hour=16),
            reserved_window=_slot_at(now, days=10, hour=16),
            prospect_timezone="UTC",
            idempotency_key=f"idem-{uuid7()}",
            hold_expires_at=now + timedelta(minutes=5),
        )
        with pytest.raises(DBAPIError, match="row-level security policy"):
            await uow.bookings.add(forged)

    # worker with bypass_rls=True sees Tenant A's untouched booking
    async with IsolatedTestUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(org_b, bypass_rls=True)
        visible = await uow.bookings.get_by_id(org_a, sub_a, booking_a.id)
        assert visible is not None
        assert visible.meeting_topic is None


async def _create_reminder_booking(
    session_factory: async_sessionmaker[AsyncSession],
    tenant: dict[str, object],
    *,
    hours_from_now: int,
    cancelled: bool = False,
    meeting_mode: str = "video",
) -> UUID:
    now: datetime = tenant["now"]  # type: ignore[assignment]
    org_id: UUID = tenant["org_id"]  # type: ignore[assignment]
    sub_id: UUID = tenant["sub_id"]  # type: ignore[assignment]
    slot_start = now + timedelta(hours=hours_from_now)
    slot = TimeWindow(slot_start, slot_start + timedelta(minutes=30))
    booking = await _add_hold(session_factory, tenant, slot)
    prospect_id = uuid7()
    email = f"client-{uuid7()}@example.com"
    meeting_id = await _insert_internal_meeting(
        session_factory, tenant, slot, is_busy=False, meeting_mode=meeting_mode
    )
    async with IsolatedTestUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(org_id)
        await uow.session.execute(
            insert(public_prospects_table).values(
                id=prospect_id,
                organization_id=org_id,
                subscription_id=sub_id,
                email=email,
                full_name="Reminder Test Client",
                created_at=now,
                updated_at=now,
            )
        )
        await uow.session.execute(
            update(meetings_table)
            .where(meetings_table.c.id == meeting_id)
            .values(meeting_url="https://meet.google.com/abc-defg-hij")
        )
        booking_to_confirm = await uow.bookings.get_by_id(
            org_id, sub_id, booking.id, for_update=True
        )
        assert booking_to_confirm is not None
        booking_to_confirm.confirm(
            prospect_id=prospect_id,
            internal_meeting_id=meeting_id,
            cancel_token_hash=f"cancel-{uuid7()}",
            now=now + timedelta(seconds=30),
        )
        if cancelled:
            booking_to_confirm.cancel(
                reason="Test cancellation", now=now + timedelta(minutes=1)
            )
        await uow.bookings.save(booking_to_confirm)
        await uow.commit()
    return meeting_id


async def _create_advisor_client_meeting(
    session_factory: async_sessionmaker[AsyncSession],
    tenant: dict[str, object],
    *,
    hours_from_now: int,
    meeting_mode: str = "phone",
) -> tuple[UUID, str]:
    now: datetime = tenant["now"]  # type: ignore[assignment]
    org_id: UUID = tenant["org_id"]  # type: ignore[assignment]
    sub_id: UUID = tenant["sub_id"]  # type: ignore[assignment]
    client_id = uuid7()
    email = f"advisor-client-{uuid7()}@example.com"
    slot_start = now + timedelta(hours=hours_from_now)
    slot = TimeWindow(slot_start, slot_start + timedelta(minutes=45))

    async with IsolatedTestUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(org_id)
        await uow.session.execute(
            insert(clients_table).values(
                id=client_id,
                organization_id=org_id,
                subscription_id=sub_id,
                display_name="Advisor Meeting Client",
                email=email,
                status="active",
                created_at=now,
                updated_at=now,
            )
        )
        await uow.commit()

    meeting_id = await _insert_internal_meeting(
        session_factory,
        tenant,
        slot,
        title="Annual Financial Review",
        client_id=client_id,
        agenda="Review savings goals and account options.",
        meeting_mode=meeting_mode,
    )
    return meeting_id, email


async def test_reminder_worker_skips_cancelled_out_of_window_and_duplicates(
    session_factory: async_sessionmaker[AsyncSession],
    seeded_tenant: dict[str, object],
    monkeypatch,
) -> None:
    now: datetime = seeded_tenant["now"]  # type: ignore[assignment]
    org_id: UUID = seeded_tenant["org_id"]  # type: ignore[assignment]
    meeting_type_id: UUID = seeded_tenant["mt_id"]  # type: ignore[assignment]

    async with IsolatedTestUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(org_id)
        await uow.session.execute(
            update(meeting_types_table)
            .where(meeting_types_table.c.id == meeting_type_id)
            .values(
                slug="tax_education",
                title="Tax Education",
                description="Discuss registered accounts and tax planning.",
                meeting_mode="phone",
            )
        )
        await uow.commit()

    due_meeting_id = await _create_reminder_booking(
        session_factory, seeded_tenant, hours_from_now=6, meeting_mode="phone"
    )
    await _create_reminder_booking(
        session_factory, seeded_tenant, hours_from_now=8, cancelled=True
    )
    await _create_reminder_booking(session_factory, seeded_tenant, hours_from_now=25)
    send = MagicMock(return_value=True)
    monkeypatch.setattr(meeting_reminder_worker, "send_meeting_reminder", send)

    assert (
        await meeting_reminder_worker.process_upcoming_reminders(
            session_factory, now=now
        )
        == 1
    )
    assert (
        await meeting_reminder_worker.process_upcoming_reminders(
            session_factory, now=now
        )
        == 0
    )
    send.assert_called_once()
    assert send.call_args.kwargs["presentation_slug"] == "tax_education"
    assert send.call_args.kwargs["meeting_title"] == "Tax Education"
    assert (
        send.call_args.kwargs["meeting_description"]
        == "Discuss registered accounts and tax planning."
    )
    assert send.call_args.kwargs["meeting_mode"] == "phone"
    assert (
        send.call_args.kwargs["meeting_url"] == "https://meet.google.com/abc-defg-hij"
    )

    async with IsolatedTestUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(None, bypass_rls=True, actor_type="system")
        rows = (
            await uow.session.execute(
                select(
                    meeting_reminders_table.c.meeting_id,
                    meeting_reminders_table.c.status,
                    meeting_reminders_table.c.attempts,
                )
            )
        ).all()
    assert [(row[0], row[1], row[2]) for row in rows] == [(due_meeting_id, "sent", 1)]


async def test_reminder_worker_includes_advisor_created_client_meetings(
    session_factory: async_sessionmaker[AsyncSession],
    seeded_tenant: dict[str, object],
    monkeypatch,
) -> None:
    now: datetime = seeded_tenant["now"]  # type: ignore[assignment]
    meeting_id, email = await _create_advisor_client_meeting(
        session_factory, seeded_tenant, hours_from_now=6
    )
    send = MagicMock(return_value=True)
    monkeypatch.setattr(meeting_reminder_worker, "send_meeting_reminder", send)

    assert (
        await meeting_reminder_worker.process_upcoming_reminders(
            session_factory, now=now
        )
        == 1
    )
    assert (
        await meeting_reminder_worker.process_upcoming_reminders(
            session_factory, now=now
        )
        == 0
    )
    send.assert_called_once()
    assert send.call_args.kwargs["to"] == email
    assert send.call_args.kwargs["recipient_name"] == "Advisor Meeting Client"
    assert send.call_args.kwargs["presentation_slug"] == "advisor_scheduled_meeting"
    assert send.call_args.kwargs["meeting_title"] == "Annual Financial Review"
    assert (
        send.call_args.kwargs["meeting_description"]
        == "Review savings goals and account options."
    )
    assert send.call_args.kwargs["meeting_mode"] == "phone"
    assert send.call_args.kwargs["timezone"] == "America/New_York"

    async with IsolatedTestUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(None, bypass_rls=True, actor_type="system")
        reminder = (
            await uow.session.execute(
                select(
                    meeting_reminders_table.c.status,
                    meeting_reminders_table.c.attempts,
                ).where(meeting_reminders_table.c.meeting_id == meeting_id)
            )
        ).one()
    assert reminder.status == "sent"
    assert reminder.attempts == 1


async def test_reminder_worker_retries_a_failed_email_within_attempt_limit(
    session_factory: async_sessionmaker[AsyncSession],
    seeded_tenant: dict[str, object],
    monkeypatch,
) -> None:
    now: datetime = seeded_tenant["now"]  # type: ignore[assignment]
    org_id: UUID = seeded_tenant["org_id"]  # type: ignore[assignment]
    meeting_id = await _create_reminder_booking(
        session_factory, seeded_tenant, hours_from_now=6
    )
    send = MagicMock(side_effect=[False, True])
    monkeypatch.setattr(meeting_reminder_worker, "send_meeting_reminder", send)

    assert (
        await meeting_reminder_worker.process_upcoming_reminders(
            session_factory, now=now
        )
        == 0
    )
    async with IsolatedTestUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(None, bypass_rls=True, actor_type="system")
        failed = (
            await uow.session.execute(
                select(
                    meeting_reminders_table.c.status,
                    meeting_reminders_table.c.attempts,
                    meeting_reminders_table.c.next_retry_at,
                    meeting_reminders_table.c.last_error,
                ).where(meeting_reminders_table.c.meeting_id == meeting_id)
            )
        ).one()
    assert failed.status == "failed"
    assert failed.attempts == 1
    assert failed.next_retry_at is not None
    assert failed.last_error == "Email provider rejected the reminder."

    async with IsolatedTestUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(org_id)
        await uow.session.execute(
            update(meeting_reminders_table)
            .where(meeting_reminders_table.c.meeting_id == meeting_id)
            .values(next_retry_at=now - timedelta(seconds=1))
        )
        await uow.commit()

    assert (
        await meeting_reminder_worker.process_upcoming_reminders(
            session_factory, now=now
        )
        == 1
    )
    assert send.call_count == 2
    async with IsolatedTestUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(None, bypass_rls=True, actor_type="system")
        delivered = (
            await uow.session.execute(
                select(
                    meeting_reminders_table.c.status,
                    meeting_reminders_table.c.attempts,
                    meeting_reminders_table.c.next_retry_at,
                    meeting_reminders_table.c.last_error,
                ).where(meeting_reminders_table.c.meeting_id == meeting_id)
            )
        ).one()
    assert delivered.status == "sent"
    assert delivered.attempts == 2
    assert delivered.next_retry_at is None
    assert delivered.last_error is None


async def test_reminder_worker_stops_after_max_attempts(
    session_factory: async_sessionmaker[AsyncSession],
    seeded_tenant: dict[str, object],
    monkeypatch,
) -> None:
    now: datetime = seeded_tenant["now"]  # type: ignore[assignment]
    org_id: UUID = seeded_tenant["org_id"]  # type: ignore[assignment]
    meeting_id = await _create_reminder_booking(
        session_factory, seeded_tenant, hours_from_now=6
    )
    send = MagicMock(return_value=False)
    monkeypatch.setattr(meeting_reminder_worker, "send_meeting_reminder", send)

    for attempt in range(meeting_reminder_worker.MAX_ATTEMPTS):
        if attempt:
            async with IsolatedTestUnitOfWork(session_factory) as uow:
                await uow.set_tenant_context(org_id)
                await uow.session.execute(
                    update(meeting_reminders_table)
                    .where(meeting_reminders_table.c.meeting_id == meeting_id)
                    .values(next_retry_at=now - timedelta(seconds=1))
                )
                await uow.commit()
        assert (
            await meeting_reminder_worker.process_upcoming_reminders(
                session_factory, now=now
            )
            == 0
        )

    assert (
        await meeting_reminder_worker.process_upcoming_reminders(
            session_factory, now=now
        )
        == 0
    )
    assert send.call_count == meeting_reminder_worker.MAX_ATTEMPTS
    async with IsolatedTestUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(None, bypass_rls=True, actor_type="system")
        exhausted = (
            await uow.session.execute(
                select(
                    meeting_reminders_table.c.status,
                    meeting_reminders_table.c.attempts,
                    meeting_reminders_table.c.next_retry_at,
                ).where(meeting_reminders_table.c.meeting_id == meeting_id)
            )
        ).one()
    assert exhausted.status == "failed"
    assert exhausted.attempts == meeting_reminder_worker.MAX_ATTEMPTS
    assert exhausted.next_retry_at is not None


async def test_reminder_worker_recovers_stale_claim(
    session_factory: async_sessionmaker[AsyncSession],
    seeded_tenant: dict[str, object],
    monkeypatch,
) -> None:
    now: datetime = seeded_tenant["now"]  # type: ignore[assignment]
    org_id: UUID = seeded_tenant["org_id"]  # type: ignore[assignment]
    sub_id: UUID = seeded_tenant["sub_id"]  # type: ignore[assignment]
    meeting_id = await _create_reminder_booking(
        session_factory, seeded_tenant, hours_from_now=6
    )
    scheduled_at = now + timedelta(hours=6)
    async with IsolatedTestUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(org_id)
        await uow.session.execute(
            insert(meeting_reminders_table).values(
                organization_id=org_id,
                subscription_id=sub_id,
                meeting_id=meeting_id,
                scheduled_at=scheduled_at,
                status="claimed",
                claimed_at=now - meeting_reminder_worker.STALE_CLAIM_AFTER,
                attempts=1,
            )
        )
        await uow.commit()

    send = MagicMock(return_value=True)
    monkeypatch.setattr(meeting_reminder_worker, "send_meeting_reminder", send)
    assert (
        await meeting_reminder_worker.process_upcoming_reminders(
            session_factory, now=now
        )
        == 1
    )
    async with IsolatedTestUnitOfWork(session_factory) as uow:
        await uow.set_tenant_context(None, bypass_rls=True, actor_type="system")
        recovered = (
            await uow.session.execute(
                select(
                    meeting_reminders_table.c.status,
                    meeting_reminders_table.c.attempts,
                ).where(meeting_reminders_table.c.meeting_id == meeting_id)
            )
        ).one()
    assert recovered.status == "sent"
    assert recovered.attempts == 2
