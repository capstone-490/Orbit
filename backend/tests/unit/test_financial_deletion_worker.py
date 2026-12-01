import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.exc import SQLAlchemyError

from scripts import financial_deletion_worker as worker


@pytest.mark.parametrize(
    "error,delay",
    [(None, 1), (SQLAlchemyError("database unavailable"), 30)],
)
async def test_worker_schedule_and_error_retry(monkeypatch, error, delay):
    session = AsyncMock()
    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=session)
    context.__aexit__ = AsyncMock(return_value=False)
    factory = MagicMock()
    factory.begin.return_value = context
    propagate = AsyncMock(side_effect=error)
    sleep = AsyncMock(side_effect=asyncio.CancelledError)
    log_exception = MagicMock()
    monkeypatch.setattr(worker, "propagate_deletions", propagate)
    monkeypatch.setattr(worker.asyncio, "sleep", sleep)
    monkeypatch.setattr(worker.logger, "exception", log_exception)

    with pytest.raises(asyncio.CancelledError):
        await worker.run_worker(factory)

    propagate.assert_awaited_once_with(session)
    sleep.assert_awaited_once_with(delay)
    assert log_exception.call_count == (1 if error else 0)
