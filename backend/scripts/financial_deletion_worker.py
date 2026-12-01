"""Propagate soft deletions to tenant financial records."""

import asyncio

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from app.infrastructure.database import build_async_engine, build_session_factory
from app.observability.logging_config import configure_logging, get_logger

logger = get_logger("app.financial_deletion_worker")


async def propagate_deletions(session: AsyncSession) -> None:
    await session.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
    await session.execute(
        text("""
            UPDATE client_financial_summaries AS summary
            SET status = 'deleted', deleted_at = client.deleted_at
            FROM clients AS client
            WHERE summary.organization_id = client.organization_id
              AND summary.subscription_id = client.subscription_id
              AND summary.client_id = client.id
              AND summary.deleted_at IS NULL AND client.deleted_at IS NOT NULL
        """)
    )
    await session.execute(
        text("""
            UPDATE client_financial_snapshots AS snapshot
            SET status = 'deleted', deleted_at = client.deleted_at
            FROM clients AS client
            WHERE snapshot.organization_id = client.organization_id
              AND snapshot.subscription_id = client.subscription_id
              AND snapshot.client_id = client.id
              AND snapshot.deleted_at IS NULL AND client.deleted_at IS NOT NULL
        """)
    )
    for table in ("client_expenses", "client_incomes", "client_assets", "client_debts"):
        await session.execute(
            text(f"""
                UPDATE {table} AS item
                SET status = 'deleted', deleted_at = snapshot.deleted_at
                FROM client_financial_snapshots AS snapshot
                WHERE item.organization_id = snapshot.organization_id
                  AND item.subscription_id = snapshot.subscription_id
                  AND item.client_id = snapshot.client_id
                  AND item.snapshot_id = snapshot.id
                  AND item.deleted_at IS NULL AND snapshot.deleted_at IS NOT NULL
            """)
        )


async def run_worker(factory: async_sessionmaker[AsyncSession]) -> None:
    logger.info("Starting financial deletion worker (one-second interval)")
    first_success = False
    while True:
        try:
            async with factory.begin() as session:
                await propagate_deletions(session)
            if not first_success:
                logger.info("Financial deletion worker completed its first scan")
                first_success = True
        except SQLAlchemyError:
            logger.exception("Financial deletion propagation failed; retrying")
            await asyncio.sleep(30)
            continue
        await asyncio.sleep(1)


async def main() -> None:
    configure_logging()
    engine = build_async_engine(
        settings.sqlalchemy_database_uri, pool_size=1, max_overflow=0
    )
    try:
        await run_worker(build_session_factory(engine))
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
