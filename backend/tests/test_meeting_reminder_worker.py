# Above 50% AI-generated
import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.exc import SQLAlchemyError

from scripts import meeting_reminder_worker

NOW = datetime(2030, 6, 1, 12, tzinfo=UTC)


@asynccontextmanager
async def _transaction():
    yield MagicMock()


def _session_factory():
    return MagicMock(begin=_transaction)


def _candidate() -> meeting_reminder_worker.ReminderCandidate:
    start = NOW + timedelta(hours=2)
    return meeting_reminder_worker.ReminderCandidate(
        meeting_id=uuid4(),
        scheduled_at=start,
        ends_at=start + timedelta(minutes=30),
        recipient_email="client@example.com",
        recipient_name="Casey Client",
        recipient_timezone="America/Toronto",
        presentation_slug="tax_education",
        meeting_url="https://meet.google.com/abc-defg-hij",
        meeting_title="Tax Education",
        meeting_description="Discuss tax planning.",
        meeting_mode="video",
    )


def _result(rows):
    mappings = MagicMock()
    mappings.all.return_value = rows
    result = MagicMock()
    result.mappings.return_value = mappings
    return result


@pytest.mark.asyncio
async def test_claim_skips_meetings_claimed_by_another_worker():
    start = NOW + timedelta(hours=2)
    meeting_id = uuid4()
    row = {
        "organization_id": uuid4(),
        "subscription_id": uuid4(),
        "meeting_id": meeting_id,
        "scheduled_at": start,
        "ends_at": start + timedelta(minutes=30),
        "recipient_email": "client@example.com",
        "recipient_name": "Casey Client",
        "recipient_timezone": "America/Toronto",
        "presentation_slug": "tax_education",
        "meeting_title": "Tax Education",
        "meeting_description": "Discuss tax planning.",
        "meeting_mode": "video",
        "meeting_url": None,
    }
    session = MagicMock()
    session.execute = AsyncMock(side_effect=[None, None, _result([row]), _result([])])

    reminders = await meeting_reminder_worker._claim_upcoming_reminders(session, NOW)

    assert reminders == []
    assert session.execute.await_count == 4


@pytest.mark.asyncio
async def test_process_upcoming_reminders_rejects_naive_scan_time():
    with pytest.raises(ValueError, match="must be timezone-aware"):
        await meeting_reminder_worker.process_upcoming_reminders(
            _session_factory(), now=datetime(2030, 6, 1, 12)
        )


@pytest.mark.parametrize(
    "error",
    [None, UnicodeError("invalid content"), ValueError("invalid reminder")],
)
@pytest.mark.asyncio
async def test_process_records_failed_delivery(monkeypatch, error: Exception | None):
    factory = _session_factory()
    candidate = _candidate()
    claim = AsyncMock(return_value=[candidate])
    record = AsyncMock()
    sender = MagicMock(return_value=False)
    if error is not None:
        sender.side_effect = error
    monkeypatch.setattr(meeting_reminder_worker, "_claim_upcoming_reminders", claim)
    monkeypatch.setattr(meeting_reminder_worker, "_record_delivery", record)
    monkeypatch.setattr(meeting_reminder_worker, "send_meeting_reminder", sender)

    sent_count = await meeting_reminder_worker.process_upcoming_reminders(
        factory, now=NOW
    )

    assert sent_count == 0
    record.assert_awaited_once()
    record_call = record.await_args
    assert record_call is not None
    assert record_call.args == (factory, candidate, "failed")
    assert record_call.kwargs["now"] == NOW
    assert record_call.kwargs["last_error"] is not None


@pytest.mark.asyncio
async def test_unexpected_delivery_error_does_not_stop_later_reminders(monkeypatch):
    factory = _session_factory()
    first, second = _candidate(), _candidate()
    claim = AsyncMock(return_value=[first, second])
    record = AsyncMock()
    sender = MagicMock(side_effect=[RuntimeError("unexpected failure"), True])
    monkeypatch.setattr(meeting_reminder_worker, "_claim_upcoming_reminders", claim)
    monkeypatch.setattr(meeting_reminder_worker, "_record_delivery", record)
    monkeypatch.setattr(meeting_reminder_worker, "send_meeting_reminder", sender)

    sent_count = await meeting_reminder_worker.process_upcoming_reminders(
        factory, now=NOW
    )

    assert sent_count == 1
    assert sender.call_count == 2
    assert [call.args[2] for call in record.await_args_list] == ["failed", "sent"]
    assert record.await_args_list[0].kwargs["last_error"] == "RuntimeError"
    assert record.await_args_list[1].kwargs["last_error"] is None


@pytest.mark.asyncio
async def test_run_worker_scans_then_waits_for_configured_interval(
    monkeypatch,
):
    stop_event = asyncio.Event()
    scan = AsyncMock(return_value=1)
    waits = []

    async def stop_after_wait(event, seconds):
        waits.append(seconds)
        event.set()

    monkeypatch.setenv("MEETING_REMINDER_INTERVAL_SECONDS", "5")
    monkeypatch.setattr(meeting_reminder_worker, "process_upcoming_reminders", scan)
    monkeypatch.setattr(meeting_reminder_worker, "_sleep_or_stop", stop_after_wait)

    await meeting_reminder_worker.run_worker(_session_factory(), stop_event=stop_event)

    scan.assert_awaited_once()
    assert waits == [5.0]


@pytest.mark.asyncio
async def test_run_worker_backs_off_after_database_error(monkeypatch):
    stop_event = asyncio.Event()
    scan = AsyncMock(side_effect=SQLAlchemyError("database unavailable"))
    waits = []

    async def stop_after_backoff(event, seconds):
        waits.append(seconds)
        event.set()

    monkeypatch.setattr(meeting_reminder_worker, "process_upcoming_reminders", scan)
    monkeypatch.setattr(meeting_reminder_worker, "_sleep_or_stop", stop_after_backoff)

    await meeting_reminder_worker.run_worker(
        _session_factory(), stop_event=stop_event, poll_interval=1
    )

    scan.assert_awaited_once()
    assert waits == [meeting_reminder_worker.ERROR_BACKOFF_SECONDS]


@pytest.mark.parametrize("interval", [0, -1, float("inf"), float("nan")])
@pytest.mark.asyncio
async def test_run_worker_rejects_invalid_poll_interval(interval):
    with pytest.raises(ValueError, match="interval must be positive"):
        await meeting_reminder_worker.run_worker(
            _session_factory(), poll_interval=interval
        )


@pytest.mark.asyncio
async def test_main_disposes_engine_if_worker_fails(monkeypatch):
    loop = MagicMock()
    loop.add_signal_handler.side_effect = NotImplementedError
    engine = MagicMock()
    engine.dispose = AsyncMock()
    factory = MagicMock()
    worker = AsyncMock(side_effect=RuntimeError("worker failed"))
    monkeypatch.setattr(
        meeting_reminder_worker.asyncio, "get_running_loop", lambda: loop
    )
    monkeypatch.setattr(meeting_reminder_worker, "configure_logging", MagicMock())
    monkeypatch.setattr(
        meeting_reminder_worker, "build_async_engine", MagicMock(return_value=engine)
    )
    monkeypatch.setattr(
        meeting_reminder_worker,
        "build_session_factory",
        MagicMock(return_value=factory),
    )
    monkeypatch.setattr(meeting_reminder_worker, "run_worker", worker)

    with pytest.raises(RuntimeError, match="worker failed"):
        await meeting_reminder_worker.main()

    assert loop.add_signal_handler.call_count == 2
    engine.dispose.assert_awaited_once()
