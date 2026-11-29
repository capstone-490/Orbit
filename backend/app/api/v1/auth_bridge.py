# 50% or more AI-generated code
from __future__ import annotations

import asyncio

from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError

from app.auth import get_current_advisor
from app.dependencies.db import get_connection


def _lookup_v1_email_by_id(advisor_id: int) -> str | None:
    try:
        with get_connection() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT email FROM t_advisors WHERE id = %s",
                (advisor_id,),
            )
            row = cur.fetchone()
            return str(row[0]).strip().lower() if row and row[0] else None
    except SQLAlchemyError:
        return None


def _lookup_v1_advisor_id_by_email(email: str) -> int | None:
    try:
        with get_connection() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT id FROM t_advisors WHERE lower(email) = lower(%s)",
                (email.strip().lower(),),
            )
            row = cur.fetchone()
            return int(row[0]) if row and row[0] is not None else None
    except SQLAlchemyError:
        return None


async def decode_v1_advisor_email(v1_token: str) -> str | None:
    """
    Validates a v1 'orbit_session' JWT signature & expiry and returns the
    advisor's email from t_advisors, or None if invalid/missing.
    """
    try:
        advisor = get_current_advisor(authorization=None, session_token=v1_token)
    except HTTPException:
        return None

    return await asyncio.to_thread(_lookup_v1_email_by_id, advisor["id"])


async def lookup_v1_advisor_id(email: str) -> int | None:
    """Resolves a verified v2 principal email back to its legacy v1 advisor id."""
    return await asyncio.to_thread(_lookup_v1_advisor_id_by_email, email)
