import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.exc import SQLAlchemyError

from scripts import financial_deletion_worker as worker


@pytest.mark.parametrize(
    "error,delay",
    [
        (None, worker.DEFAULT_POLL_INTERVAL_SECONDS),
        (SQLAlchemyError("database unavailable"), worker.ERROR_BACKOFF_SECONDS),
        (OSError("connection refused"), worker.ERROR_BACKOFF_SECONDS),
    ],
)
async def test_worker_schedule_and_error_retry(monkeypatch, error, delay):
    monkeypatch.delenv("DELETION_WORKER_INTERVAL_SECONDS", raising=False)

    session = AsyncMock()
    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=session)
    context.__aexit__ = AsyncMock(return_value=False)
    factory = MagicMock()
    factory.begin.return_value = context

    propagate = AsyncMock(return_value=0, side_effect=error)
    delays: list[float] = []

    async def fake_sleep_or_stop(stop: asyncio.Event, seconds: float) -> None:
        delays.append(seconds)
        stop.set()

    log_exception = MagicMock()
    monkeypatch.setattr(worker, "propagate_deletions", propagate)
    monkeypatch.setattr(worker, "_sleep_or_stop", fake_sleep_or_stop)
    monkeypatch.setattr(worker.logger, "exception", log_exception)

    await worker.run_worker(factory)

    propagate.assert_awaited_once_with(session)
    assert delays == [delay]
    assert log_exception.call_count == (1 if error else 0)
