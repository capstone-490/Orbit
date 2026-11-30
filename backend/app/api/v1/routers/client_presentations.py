# 50% or more AI-generated code

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.auth import get_current_advisor
from app.dependencies.db import get_connection

router = APIRouter(
    prefix="/clients/{client_id}/presentations",
    tags=["Client presentations"],
    dependencies=[Depends(get_current_advisor)],
)


class PresentationStatusUpdate(BaseModel):
    status: Literal["not_started", "in_progress", "completed"]


@router.get("")
def list_client_presentations(
    client_id: int,
    advisor: dict[str, int] = Depends(get_current_advisor),
):
    with get_connection(str(advisor["id"]), "Advisor") as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT p.slug, p.name, p.stage, p.deck_url,
                   COALESCE(s.status, 'not_started') AS status,
                   s.completed_at, s.updated_at
            FROM t_presentation_catalog AS p
            LEFT JOIN t_client_presentation_status AS s
              ON s.presentation_id = p.id AND s.client_id = %(client_id)s
            WHERE EXISTS (
                SELECT 1 FROM t_clients AS c
                WHERE c.id = %(client_id)s AND c.advisor_id = %(advisor_id)s
            )
            ORDER BY p.sort_order
            """,
            {"client_id": client_id, "advisor_id": advisor["id"]},
        )
        rows = cur.fetchall()

    if not rows:
        raise HTTPException(status_code=404, detail="Client not found")

    return [
        {
            "slug": row[0],
            "name": row[1],
            "stage": row[2],
            "deck_url": row[3],
            "status": row[4],
            "completed_at": row[5],
            "updated_at": row[6],
        }
        for row in rows
    ]


@router.put("/{presentation_slug}")
def update_client_presentation_status(
    client_id: int,
    presentation_slug: str,
    update: PresentationStatusUpdate,
    advisor: dict[str, int] = Depends(get_current_advisor),
):
    with get_connection(str(advisor["id"]), "Advisor") as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO t_client_presentation_status (
                client_id, presentation_id, status, completed_at
            )
            SELECT c.id, p.id, %(status)s,
                   CASE WHEN %(status)s = 'completed' THEN CURRENT_DATE END
            FROM t_clients AS c
            CROSS JOIN t_presentation_catalog AS p
            WHERE c.id = %(client_id)s
              AND c.advisor_id = %(advisor_id)s
              AND p.slug = %(presentation_slug)s
            ON CONFLICT (client_id, presentation_id)
            DO UPDATE SET
                status = EXCLUDED.status,
                completed_at = EXCLUDED.completed_at,
                updated_at = NOW()
            RETURNING status, completed_at, updated_at
            """,
            {
                "status": update.status,
                "client_id": client_id,
                "advisor_id": advisor["id"],
                "presentation_slug": presentation_slug,
            },
        )
        row = cur.fetchone()

    if row is None:
        raise HTTPException(status_code=404, detail="Client or presentation not found")

    return {"status": row[0], "completed_at": row[1], "updated_at": row[2]}
