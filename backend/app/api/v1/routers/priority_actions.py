# Substantial AI assistance used; verified with backend unit tests.
import os
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg import Error as PsycopgError
from psycopg.rows import dict_row

from app.auth import get_current_advisor
from app.dependencies.db import get_connection
from app.observability.logging_config import get_logger
from app.services.ai_suggestions import get_ai_gateway, get_suggestions
from app.services.priority_actions import (
    DUE_SOON_DAYS,
    HIGH_PRIORITY_WINDOW_DAYS,
    URGENCY_ORDER,
    describe_urgency,
)

router = APIRouter(prefix="/priority-actions", tags=["Priority Actions"])
logger = get_logger("app.api.priority_actions")

V1_ACTIVE_STATUSES = ("Pending", "In Progress")
V1_PRIORITY_ORDER = {"High": 0, "Medium": 1, "Low": 2}


def _rank_v1_priority_actions(
    follow_ups: list[dict[str, Any]], today: date
) -> list[dict[str, Any]]:
    actions: list[dict[str, Any]] = []
    for item in follow_ups:
        if item.get("status") not in V1_ACTIVE_STATUSES:
            continue
        due_date: date = item["due_date"]
        days_until_due = (due_date - today).days
        if days_until_due < 0:
            urgency = "overdue"
        elif days_until_due <= DUE_SOON_DAYS:
            urgency = "due_soon"
        elif (
            item.get("priority") == "High"
            and days_until_due <= HIGH_PRIORITY_WINDOW_DAYS
        ):
            urgency = "high_priority"
        else:
            continue
        # Explicitly whitelist response fields so client PII is never leaked.
        actions.append(
            {
                "follow_up_id": item["id"],
                "client_id": item["client_id"],
                "client_name": item.get("client_name"),
                "reason": item["reason"],
                "financial_planning_stage": item.get("financial_planning_stage"),
                "due_date": due_date,
                "priority": item["priority"],
                "status": item["status"],
                "urgency": urgency,
                "days_until_due": days_until_due,
                "urgency_reason": describe_urgency(urgency, days_until_due),
            }
        )
    actions.sort(
        key=lambda a: (
            URGENCY_ORDER[a["urgency"]],
            V1_PRIORITY_ORDER.get(a.get("priority", ""), len(V1_PRIORITY_ORDER)),
            a["due_date"],
            a["follow_up_id"],
        )
    )
    return actions


def _today() -> date:
    timezone = ZoneInfo(os.getenv("ORBIT_TIMEZONE", "America/Toronto"))
    return datetime.now(timezone).date()


def _fetch_candidate_follow_ups(advisor_id: int, horizon: date) -> list[dict[str, Any]]:
    """Active follow-ups for this advisor that are due on or before `horizon`.

    The clients join also checks advisor_id so a follow-up can never surface a
    client that is not assigned to the signed-in advisor.
    """
    try:
        with (
            get_connection(str(advisor_id), "Advisor") as conn,
            conn.cursor(row_factory=dict_row) as cur,
        ):
            cur.execute(
                """
                SELECT f.id, f.client_id, c.name AS client_name,
                       c.email AS client_email,
                       c.phone_number AS client_phone_number,
                       c.address AS client_address,
                       c.occupation AS client_occupation,
                       f.reason,
                       f.financial_planning_stage::text AS financial_planning_stage,
                       f.due_date, f.priority::text AS priority,
                       f.status::text AS status
                FROM follow_ups f
                JOIN t_clients c
                  ON c.id = f.client_id AND c.advisor_id = f.advisor_id
                WHERE f.advisor_id = %s
                  AND f.status::text = ANY(%s)
                  AND f.due_date <= %s
                """,
                (advisor_id, list(V1_ACTIVE_STATUSES), horizon),
            )
            return cur.fetchall()
    except PsycopgError as error:
        logger.error(
            "Failed to retrieve priority actions",
            extra={"advisor_id": advisor_id},
        )
        raise HTTPException(
            status_code=500, detail="Unable to retrieve priority actions."
        ) from error


def _ranked_actions(
    advisor_id: int,
    *,
    include_pii: bool = False,
) -> list[dict[str, Any]]:
    today = _today()
    horizon = today + timedelta(days=HIGH_PRIORITY_WINDOW_DAYS)

    follow_ups = _fetch_candidate_follow_ups(advisor_id, horizon)
    actions = _rank_v1_priority_actions(follow_ups, today)

    if include_pii:
        source = {item["id"]: item for item in follow_ups}
        for action in actions:
            original = source[action["follow_up_id"]]
            for field in (
                "client_email",
                "client_phone_number",
                "client_address",
                "client_occupation",
            ):
                action[field] = original.get(field)

    return actions


@router.get("")
def list_priority_actions(
    limit: int = Query(default=5, ge=1, le=50),
    advisor: dict[str, int] = Depends(get_current_advisor),
) -> dict[str, Any]:
    actions = _ranked_actions(advisor["id"])
    return {"items": actions[:limit], "total": len(actions)}


@router.get("/suggestions")
def list_priority_action_suggestions(
    advisor: dict[str, int] = Depends(get_current_advisor),
) -> dict[str, Any]:
    actions = _ranked_actions(
        advisor["id"],
        include_pii=True,
    )
    return get_suggestions(actions, get_ai_gateway())
