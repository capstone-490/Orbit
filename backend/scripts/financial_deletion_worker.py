"""Propagate soft deletions to tenant financial records."""

from __future__ import annotations

import asyncio
import os
import signal
from typing import cast

from sqlalchemy import text
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from app.infrastructure.database import build_async_engine, build_session_factory
from app.observability.logging_config import configure_logging, get_logger

logger = get_logger("app.financial_deletion_worker")

DEFAULT_POLL_INTERVAL_SECONDS = 60.0
ERROR_BACKOFF_SECONDS = 30.0
ITEM_TABLES = (
    "client_expenses",
    "client_incomes",
    "client_assets",
    "client_debts",
)


async def propagate_deletions(session: AsyncSession) -> int:
    """Propagates soft-deletes from clients -> snapshots -> financial items.

    Returns total number of descendant rows marked deleted.
    """
    await session.execute(
        text("""
            SELECT
                set_config('app.bypass_rls', 'on', true),
                set_config('app.actor_type', 'system', true),
                set_config('app.actor_id', 'financial_deletion_worker', true)
        """)
    )

    total_updated = 0

    for stmt in (
        """
        UPDATE client_financial_summaries AS summary
        SET status = 'deleted', deleted_at = client.deleted_at
        FROM clients AS client
        WHERE summary.organization_id = client.organization_id
          AND summary.subscription_id = client.subscription_id
          AND summary.client_id = client.id
          AND summary.deleted_at IS NULL
          AND client.deleted_at IS NOT NULL
        """,
        # Must run BEFORE item tables so finalized snapshots transition to 'deleted'
        # before prevent_finalized_snapshot_item_mutation() checks parent status.
        """
        UPDATE client_financial_snapshots AS snapshot
        SET status = 'deleted', deleted_at = client.deleted_at
        FROM clients AS client
        WHERE snapshot.organization_id = client.organization_id
          AND snapshot.subscription_id = client.subscription_id
          AND snapshot.client_id = client.id
          AND snapshot.deleted_at IS NULL
          AND client.deleted_at IS NOT NULL
        """,
        """
        UPDATE client_protection_needs AS cn
        SET status = 'deleted', deleted_at = client.deleted_at
        FROM clients AS client
        WHERE cn.organization_id = client.organization_id
          AND cn.subscription_id = client.subscription_id
          AND cn.client_id = client.id
          AND cn.deleted_at IS NULL
          AND client.deleted_at IS NOT NULL
        """,
    ):
        result = cast(CursorResult, await session.execute(text(stmt)))
        total_updated += result.rowcount or 0

    for table in ITEM_TABLES:
        result = cast(
            CursorResult,
            await session.execute(
                text(f"""
                    UPDATE {table} AS item
                    SET status = 'deleted', deleted_at = snapshot.deleted_at
                    FROM client_financial_snapshots AS snapshot
                    WHERE item.organization_id = snapshot.organization_id
                    AND item.subscription_id = snapshot.subscription_id
                    AND item.client_id = snapshot.client_id
                    AND item.snapshot_id = snapshot.id
                    AND item.deleted_at IS NULL
                    AND snapshot.deleted_at IS NOT NULL
                """)
            ),
        )
        total_updated += result.rowcount or 0

    return total_updated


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
            os.getenv("DELETION_WORKER_INTERVAL_SECONDS", DEFAULT_POLL_INTERVAL_SECONDS)
        )
    )
    stop = stop_event or asyncio.Event()
    logger.info("Starting financial deletion worker (interval=%.1fs)", interval)
    first_success = False

    while not stop.is_set():
        try:
            async with factory.begin() as session:
                updated = await propagate_deletions(session)
            if not first_success:
                logger.info("Financial deletion worker completed its first scan")
                first_success = True
            if updated > 0:
                logger.info(
                    "Propagated soft-deletes to %d financial record(s)", updated
                )
        except SQLAlchemyError, OSError, TimeoutError:
            logger.exception("Financial deletion propagation failed; retrying")
            await _sleep_or_stop(stop, ERROR_BACKOFF_SECONDS)
            continue

        await _sleep_or_stop(stop, interval)

    logger.info("Financial deletion worker stopped cleanly")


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
