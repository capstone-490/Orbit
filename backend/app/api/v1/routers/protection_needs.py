# Substantial AI assistance used
# 50% or more AI-generated
# AI was used to assist with API endpoint development, SQL queries,
# validation, and error handling. The business logic was designed and
# implemented by me with AI assistance. All AI-generated code was
# manually reviewed, adapted, and tested to ensure correctness.
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.auth import get_current_advisor
from app.dependencies.db import get_connection

router = APIRouter(
    tags=["Protection Needs"],
    dependencies=[Depends(get_current_advisor)],
)


class ProtectionNeedCreate(BaseModel):
    type: Literal[
        "Debt Repayment",
        "Income Replacement",
        "Mortgage Repayment",
        "Education Funding",
        "Final Expenses",
        "Emergency Fund",
    ]
    amount: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    secured: bool


class ProtectionNeedsCreate(BaseModel):
    protection_needs: list[ProtectionNeedCreate]


@router.get("/clients/{client_id}/protection-needs")
def get_client_protection_needs(
    client_id: int,
    advisor: dict[str, int] = Depends(get_current_advisor),
):
    with get_connection(str(advisor["id"]), "Advisor") as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT id
            FROM t_clients
            WHERE id = %(client_id)s
              AND advisor_id = %(advisor_id)s
            """,
            {
                "client_id": client_id,
                "advisor_id": advisor["id"],
            },
        )

        if cur.fetchone() is None:
            raise HTTPException(
                status_code=404,
                detail="Client not found",
            )

        cur.execute(
            """
            SELECT p.id, p.client_id, p.type, p.amount,
                   p.secured, p.created_at, p.updated_at
            FROM t_protection_needs AS p
            JOIN t_clients AS c ON c.id = p.client_id
            WHERE p.client_id = %(client_id)s
              AND c.advisor_id = %(advisor_id)s
            ORDER BY p.id
            """,
            {
                "client_id": client_id,
                "advisor_id": advisor["id"],
            },
        )

        columns = [column.name for column in cur.description]
        rows = cur.fetchall()

    return [dict(zip(columns, row)) for row in rows]


@router.post("/clients/{client_id}/protection-needs", status_code=201)
def create_client_protection_needs(
    client_id: int,
    payload: ProtectionNeedsCreate,
    advisor: dict[str, int] = Depends(get_current_advisor),
):
    saved_protection_needs = []

    with get_connection(str(advisor["id"]), "Advisor") as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT id
            FROM t_clients
            WHERE id = %(client_id)s
              AND advisor_id = %(advisor_id)s
            FOR UPDATE
            """,
            {
                "client_id": client_id,
                "advisor_id": advisor["id"],
            },
        )

        if cur.fetchone() is None:
            raise HTTPException(
                status_code=404,
                detail="Client not found",
            )

        for protection in payload.protection_needs:
            cur.execute(
                """
                INSERT INTO t_protection_needs (
                    client_id,
                    type,
                    amount,
                    secured
                )
                VALUES (
                    %(client_id)s,
                    %(type)s,
                    %(amount)s,
                    %(secured)s
                )
                RETURNING id, client_id, type, amount,
                          secured, created_at, updated_at
                """,
                {
                    "client_id": client_id,
                    "type": protection.type,
                    "amount": protection.amount,
                    "secured": protection.secured,
                },
            )

            columns = [column.name for column in cur.description]
            row = cur.fetchone()
            saved_protection_needs.append(dict(zip(columns, row)))

    return {
        "message": "Protection needs saved successfully",
        "protection_needs": saved_protection_needs,
    }


@router.put("/clients/{client_id}/protection-needs/{protection_id}")
def update_client_protection_need(
    client_id: int,
    protection_id: int,
    payload: ProtectionNeedCreate,
    advisor: dict[str, int] = Depends(get_current_advisor),
):
    with get_connection(str(advisor["id"]), "Advisor") as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT id
            FROM t_clients
            WHERE id = %(client_id)s
              AND advisor_id = %(advisor_id)s
            FOR UPDATE
            """,
            {
                "client_id": client_id,
                "advisor_id": advisor["id"],
            },
        )

        if cur.fetchone() is None:
            raise HTTPException(
                status_code=404,
                detail="Client not found",
            )

        cur.execute(
            """
            UPDATE t_protection_needs
            SET type = %(type)s,
                amount = %(amount)s,
                secured = %(secured)s,
                updated_at = now()
            WHERE id = %(protection_id)s
              AND client_id = %(client_id)s
            RETURNING id, client_id, type, amount,
                      secured, created_at, updated_at
            """,
            {
                "protection_id": protection_id,
                "client_id": client_id,
                "type": payload.type,
                "amount": payload.amount,
                "secured": payload.secured,
            },
        )

        row = cur.fetchone()

        if row is None:
            raise HTTPException(
                status_code=404,
                detail="Protection need not found",
            )

        columns = [column.name for column in cur.description]
        updated_protection = dict(zip(columns, row))

    return {
        "message": "Protection need updated successfully",
        "protection_need": updated_protection,
    }


@router.delete("/clients/{client_id}/protection-needs/{protection_id}")
def delete_client_protection_need(
    client_id: int,
    protection_id: int,
    advisor: dict[str, int] = Depends(get_current_advisor),
):
    with get_connection(str(advisor["id"]), "Advisor") as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT id
            FROM t_clients
            WHERE id = %(client_id)s
              AND advisor_id = %(advisor_id)s
            FOR UPDATE
            """,
            {
                "client_id": client_id,
                "advisor_id": advisor["id"],
            },
        )

        if cur.fetchone() is None:
            raise HTTPException(
                status_code=404,
                detail="Client not found",
            )

        cur.execute(
            """
            DELETE FROM t_protection_needs
            WHERE id = %(protection_id)s
              AND client_id = %(client_id)s
            RETURNING id
            """,
            {
                "protection_id": protection_id,
                "client_id": client_id,
            },
        )

        if cur.fetchone() is None:
            raise HTTPException(
                status_code=404,
                detail="Protection need not found",
            )

    return {
        "message": "Protection need deleted successfully",
    }
