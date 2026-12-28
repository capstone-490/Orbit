# 50% or more AI-generated code

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from enum import Enum
from typing import Any, TypeVar
from uuid import UUID

from sqlalchemy import ColumnElement, RowMapping, Select, Table, and_, select
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Executable

from app.domain.structs import TimeWindow
from app.infrastructure.tables import clients_table

PG_EXCLUSION_VIOLATION_SQLSTATE = "23P01"
PG_UNIQUE_VIOLATION_SQLSTATE = "23505"

E = TypeVar("E", bound=Enum)


class BaseSqlAlchemyRepository:
    """Shared async execution helpers for SQLAlchemy Core repositories."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def _first(self, stmt: Executable) -> RowMapping | None:
        return (await self._session.execute(stmt)).mappings().first()

    async def _one(self, stmt: Executable) -> RowMapping:
        return (await self._session.execute(stmt)).mappings().one()

    async def _all(self, stmt: Executable) -> Sequence[RowMapping]:
        return (await self._session.execute(stmt)).mappings().all()

    async def _scalar_one(self, stmt: Executable) -> Any:
        return (await self._session.execute(stmt)).scalar_one()

    async def _scalar_one_or_none(self, stmt: Executable) -> Any:
        return (await self._session.execute(stmt)).scalar_one_or_none()


def active_subscription_select(
    table: Table,
    organization_id: UUID,
    subscription_id: UUID,
) -> Select:
    """Enforces org, subscription, and soft-delete scoping on resource reads."""
    return select(table).where(
        table.c.organization_id == organization_id,
        table.c.subscription_id == subscription_id,
        table.c.deleted_at.is_(None),
    )


def subscription_pk_where(
    table: Table,
    organization_id: UUID,
    subscription_id: UUID,
    entity_id: UUID,
) -> ColumnElement[bool]:
    """Composite tenant + primary key filter for scoped updates."""
    return and_(
        table.c.organization_id == organization_id,
        table.c.subscription_id == subscription_id,
        table.c.id == entity_id,
    )


def active_client_join_on(source_table: Table) -> ColumnElement[bool]:
    """Standard tenant-scoped join predicate from a resource table to active clients."""
    c = clients_table
    return and_(
        c.c.organization_id == source_table.c.organization_id,
        c.c.subscription_id == source_table.c.subscription_id,
        c.c.id == source_table.c.client_id,
        c.c.deleted_at.is_(None),
    )


def enum_or_none[E: Enum](enum_cls: type[E], raw: Any) -> E | None:
    return enum_cls(str(raw)) if raw is not None else None


# pg uses tstzrange to store time ranges with tz info
# convert our domain time window into the format pg expects
def _to_pg_tstzrange(window: TimeWindow) -> Range[datetime]:
    """Converts TimeWindow into SQLAlchemy PostgreSQL [start, end) Range."""
    return Range(lower=window.start_at, upper=window.end_at, bounds="[)", empty=False)


# convert the database range back into our own time window object
# reject unbounded ranges since our time windows need a start and end
def _from_pg_tstzrange(pg_range: Range[datetime]) -> TimeWindow:
    """Converts sqlalchemy pgsgql Range into TimeWindow."""
    if pg_range.lower is None or pg_range.upper is None:
        raise ValueError("Database returned an unbounded tstzrange.")
    return TimeWindow(start_at=pg_range.lower, end_at=pg_range.upper)


# pg uses sqlstate 23p01 when an exclusion constraint is violated
# check the error code to detect overlapping bookings or meetings
def _is_exclusion_violation(exc: DBAPIError) -> bool:
    """
    Detects PostgreSQL SQLSTATE 23P01 raised by:
      1. excl_bookings_no_advisor_overlap GiST constraint, OR
      2. trg_bookings_jit_evict_and_check_meetings trigger, OR
      3. trg_meetings_check_booking_conflicts trigger, OR
      4. excl_meetings_no_advisor_busy_overlap GiST constraint.
    """
    orig = getattr(exc, "orig", None)
    sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    if sqlstate == PG_EXCLUSION_VIOLATION_SQLSTATE:
        return True
    error_text = str(exc)
    return (
        PG_EXCLUSION_VIOLATION_SQLSTATE in error_text
        or "excl_bookings_no_advisor_overlap" in error_text
        or "excl_meetings_no_advisor_busy_overlap" in error_text
    )


# check for duplicate records using pg unique violation code
def _is_unique_violation(exc: DBAPIError, constraint_name: str | None = None) -> bool:
    orig = getattr(exc, "orig", None)
    sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    if sqlstate == PG_UNIQUE_VIOLATION_SQLSTATE:
        return constraint_name is None or constraint_name in str(exc)
    return constraint_name is not None and constraint_name in str(exc)
