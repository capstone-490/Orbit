# Above 50% AI-generated
"""Send one-time reminders for confirmed meetings starting within 24 hours."""

from __future__ import annotations

import asyncio
import math
import os
import signal
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from sqlalchemy import and_, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import RowMapping
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from app.domain.enums import BookingStatus, MeetingCompletionStatus
from app.infrastructure import tables
from app.infrastructure.database import build_async_engine, build_session_factory
from app.observability.logging_config import configure_logging, get_logger
from app.services.booking_emails import send_meeting_reminder

logger = get_logger("app.meeting_reminder_worker")

DEFAULT_POLL_INTERVAL_SECONDS = 60.0
ERROR_BACKOFF_SECONDS = 30.0
MAX_BATCH_SIZE = 100
MAX_ATTEMPTS = 3
RETRY_DELAY = timedelta(minutes=5)
STALE_CLAIM_AFTER = timedelta(minutes=10)


@dataclass(frozen=True, slots=True)
class ReminderCandidate:
    meeting_id: UUID
    scheduled_at: datetime
    ends_at: datetime
    recipient_email: str
    recipient_name: str | None
    recipient_timezone: str
    presentation_slug: str
    meeting_url: str | None
    meeting_title: str
    meeting_description: str | None
    meeting_mode: str


async def _set_system_context(session: AsyncSession) -> None:
    await session.execute(
        text("""
            SELECT
                set_config('app.current_org_id', '', true),
                set_config('app.bypass_rls', 'on', true),
                set_config('app.actor_type', 'system', true),
                set_config('app.actor_id', 'booking_reminder_worker', true)
        """)
    )


def _due_meetings_query(now: datetime, window_end: datetime):
    meetings = tables.meetings_table
    bookings = tables.bookings_table
    reminders = tables.meeting_reminders_table
    clients = tables.clients_table
    meeting_types = tables.meeting_types_table
    prospects = tables.public_prospects_table
    advisors = tables.advisor_profiles_table
    start_at = func.lower(meetings.c.scheduled_range)
    recipient_email = func.coalesce(prospects.c.email, clients.c.email)
    reminder_join = and_(
        reminders.c.meeting_id == meetings.c.id,
        reminders.c.scheduled_at == start_at,
    )
    retryable_reminder = or_(
        and_(
            reminders.c.status == "failed",
            reminders.c.next_retry_at <= now,
            reminders.c.attempts < MAX_ATTEMPTS,
        ),
        and_(
            reminders.c.status == "claimed",
            reminders.c.claimed_at <= now - STALE_CLAIM_AFTER,
            reminders.c.attempts < MAX_ATTEMPTS,
        ),
    )
    meeting_joins = (
        meetings.outerjoin(
            bookings,
            and_(
                bookings.c.organization_id == meetings.c.organization_id,
                bookings.c.subscription_id == meetings.c.subscription_id,
                bookings.c.internal_meeting_id == meetings.c.id,
            ),
        )
        .outerjoin(
            prospects,
            and_(
                prospects.c.organization_id == bookings.c.organization_id,
                prospects.c.subscription_id == bookings.c.subscription_id,
                prospects.c.id == bookings.c.prospect_id,
            ),
        )
        .outerjoin(
            clients,
            and_(
                clients.c.organization_id == meetings.c.organization_id,
                clients.c.subscription_id == meetings.c.subscription_id,
                clients.c.id == meetings.c.client_id,
            ),
        )
        .outerjoin(
            meeting_types,
            and_(
                meeting_types.c.organization_id == meetings.c.organization_id,
                meeting_types.c.subscription_id == meetings.c.subscription_id,
                meeting_types.c.id
                == func.coalesce(
                    meetings.c.meeting_type_id, bookings.c.meeting_type_id
                ),
            ),
        )
        .outerjoin(
            advisors,
            and_(
                advisors.c.organization_id == meetings.c.organization_id,
                advisors.c.membership_id == meetings.c.advisor_membership_id,
            ),
        )
        .outerjoin(reminders, reminder_join)
    )
    return (
        select(
            meetings.c.id.label("meeting_id"),
            meetings.c.organization_id,
            meetings.c.subscription_id,
            start_at.label("scheduled_at"),
            func.upper(meetings.c.scheduled_range).label("ends_at"),
            recipient_email.label("recipient_email"),
            func.coalesce(prospects.c.full_name, clients.c.display_name).label(
                "recipient_name"
            ),
            func.coalesce(
                bookings.c.prospect_timezone,
                advisors.c.timezone,
                "America/Toronto",
            ).label("recipient_timezone"),
            func.coalesce(meeting_types.c.slug, "advisor_scheduled_meeting").label(
                "presentation_slug"
            ),
            func.coalesce(meeting_types.c.title, meetings.c.title).label(
                "meeting_title"
            ),
            func.coalesce(meeting_types.c.description, meetings.c.agenda).label(
                "meeting_description"
            ),
            meetings.c.meeting_mode,
            meetings.c.meeting_url,
        )
        .select_from(meeting_joins)
        .where(
            meetings.c.completion_status.in_(
                (
                    MeetingCompletionStatus.SCHEDULED.value,
                    MeetingCompletionStatus.RESCHEDULED.value,
                )
            ),
            meetings.c.deleted_at.is_(None),
            or_(
                bookings.c.id.is_(None),
                bookings.c.status == BookingStatus.CONFIRMED.value,
            ),
            start_at > now,
            start_at <= window_end,
            recipient_email.is_not(None),
            or_(reminders.c.meeting_id.is_(None), retryable_reminder),
        )
        .order_by(start_at)
        .limit(MAX_BATCH_SIZE)
        .with_for_update(of=meetings, skip_locked=True)
    )


def _candidate_from_row(row: RowMapping) -> ReminderCandidate:
    return ReminderCandidate(
        meeting_id=row["meeting_id"],
        scheduled_at=row["scheduled_at"],
        ends_at=row["ends_at"],
        recipient_email=row["recipient_email"],
        recipient_name=row["recipient_name"],
        recipient_timezone=row["recipient_timezone"],
        presentation_slug=row["presentation_slug"],
        meeting_url=row["meeting_url"],
        meeting_title=row["meeting_title"],
        meeting_description=row["meeting_description"],
        meeting_mode=row["meeting_mode"],
    )


async def _claim_upcoming_reminders(
    session: AsyncSession, now: datetime
) -> list[ReminderCandidate]:
    reminders = tables.meeting_reminders_table
    await _set_system_context(session)
    window_end = now + timedelta(hours=24)
    await session.execute(
        update(reminders)
        .where(
            reminders.c.status == "claimed",
            reminders.c.claimed_at <= now - STALE_CLAIM_AFTER,
            reminders.c.attempts >= MAX_ATTEMPTS,
        )
        .values(
            status="failed",
            next_retry_at=None,
            last_error="Retry limit reached after a stale claim.",
        )
    )
    result = await session.execute(_due_meetings_query(now, window_end))
    rows = result.mappings().all()
    if not rows:
        return []

    claim_stmt = (
        pg_insert(reminders)
        .values(
            [
                {
                    "organization_id": row["organization_id"],
                    "subscription_id": row["subscription_id"],
                    "meeting_id": row["meeting_id"],
                    "scheduled_at": row["scheduled_at"],
                    "status": "claimed",
                    "claimed_at": now,
                    "attempts": 1,
                }
                for row in rows
            ]
        )
        .on_conflict_do_update(
            index_elements=[reminders.c.meeting_id, reminders.c.scheduled_at],
            set_={
                "status": "claimed",
                "claimed_at": now,
                "attempts": reminders.c.attempts + 1,
                "next_retry_at": None,
                "last_error": None,
            },
            where=and_(
                reminders.c.attempts < MAX_ATTEMPTS,
                or_(
                    and_(
                        reminders.c.status == "failed",
                        reminders.c.next_retry_at <= now,
                    ),
                    and_(
                        reminders.c.status == "claimed",
                        reminders.c.claimed_at <= now - STALE_CLAIM_AFTER,
                    ),
                ),
            ),
        )
        .returning(reminders.c.meeting_id, reminders.c.scheduled_at)
    )
    claimed_result = await session.execute(claim_stmt)
    claimed_keys = {
        (row["meeting_id"], row["scheduled_at"])
        for row in claimed_result.mappings().all()
    }
    return [
        _candidate_from_row(row)
        for row in rows
        if (row["meeting_id"], row["scheduled_at"]) in claimed_keys
    ]


async def _record_delivery(
    factory: async_sessionmaker[AsyncSession],
    reminder: ReminderCandidate,
    status: Literal["sent", "failed"],
    *,
    now: datetime,
    last_error: str | None = None,
) -> None:
    reminders = tables.meeting_reminders_table
    async with factory.begin() as session:
        await _set_system_context(session)
        await session.execute(
            update(reminders)
            .where(
                reminders.c.meeting_id == reminder.meeting_id,
                reminders.c.scheduled_at == reminder.scheduled_at,
                reminders.c.status == "claimed",
            )
            .values(
                status=status,
                sent_at=func.now() if status == "sent" else None,
                next_retry_at=now + RETRY_DELAY if status == "failed" else None,
                last_error=last_error if status == "failed" else None,
            )
        )


async def process_upcoming_reminders(
    factory: async_sessionmaker[AsyncSession],
    *,
    now: datetime | None = None,
) -> int:
    current_time = now or datetime.now(UTC)
    if current_time.tzinfo is None or current_time.utcoffset() is None:
        raise ValueError("Reminder scan time must be timezone-aware.")
    current_time = current_time.astimezone(UTC)

    async with factory.begin() as session:
        reminders_to_send = await _claim_upcoming_reminders(session, current_time)

    sent_count = 0
    for reminder in reminders_to_send:
        last_error = None
        try:
            sent = await asyncio.to_thread(
                send_meeting_reminder,
                to=reminder.recipient_email,
                recipient_name=reminder.recipient_name,
                presentation_slug=reminder.presentation_slug,
                meeting_id=str(reminder.meeting_id),
                start=reminder.scheduled_at,
                end=reminder.ends_at,
                timezone=reminder.recipient_timezone,
                meeting_url=reminder.meeting_url,
                meeting_title=reminder.meeting_title,
                meeting_description=reminder.meeting_description,
                meeting_mode=reminder.meeting_mode,
            )
        except Exception as exc:  # noqa: BLE001 - isolate failures to this reminder.
            logger.error("Booking reminder attempt failed (%s).", type(exc).__name__)
            sent = False
            last_error = type(exc).__name__

        if not sent and last_error is None:
            last_error = "Email provider rejected the reminder."
        await _record_delivery(
            factory,
            reminder,
            "sent" if sent else "failed",
            now=current_time,
            last_error=last_error,
        )
        sent_count += int(sent)
    return sent_count


async def _sleep_or_stop(stop_event: asyncio.Event, seconds: float) -> None:
    try:
        await asyncio.wait_for(stop_event.wait(), timeout=seconds)
    except TimeoutError:
        pass


async def run_worker(
    factory: async_sessionmaker[AsyncSession],
    *,
    stop_event: asyncio.Event | None = None,
    poll_interval: float | None = None,
) -> None:
    interval = (
        poll_interval
        if poll_interval is not None
        else float(
            os.getenv(
                "MEETING_REMINDER_INTERVAL_SECONDS",
                DEFAULT_POLL_INTERVAL_SECONDS,
            )
        )
    )
    if not math.isfinite(interval) or interval <= 0:
        raise ValueError("Meeting reminder poll interval must be positive.")

    stop = stop_event or asyncio.Event()
    logger.info("Starting meeting reminder worker (interval=%.1fs)", interval)
    first_success = False
    while not stop.is_set():
        try:
            sent_count = await process_upcoming_reminders(factory)
            if not first_success:
                logger.info("Meeting reminder worker completed its first scan")
                first_success = True
            if sent_count:
                logger.info("Sent %d scheduled meeting reminder(s)", sent_count)
        except (SQLAlchemyError, OSError, TimeoutError, ValueError) as exc:
            logger.error(
                "Meeting reminder scan failed (%s); retrying.",
                type(exc).__name__,
            )
            await _sleep_or_stop(stop, ERROR_BACKOFF_SECONDS)
            continue

        await _sleep_or_stop(stop, interval)
    logger.info("Meeting reminder worker stopped cleanly")


async def main() -> None:
    configure_logging()
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    engine = build_async_engine(
        settings.sqlalchemy_database_uri, pool_size=1, max_overflow=0
    )
    try:
        await run_worker(build_session_factory(engine), stop_event=stop_event)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
