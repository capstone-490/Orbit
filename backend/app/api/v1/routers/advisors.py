from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from psycopg import Error as PsycopgError
from psycopg.rows import dict_row
from pydantic import BaseModel, Field, field_validator, model_validator

from app.auth import get_current_advisor
from app.dependencies.db import get_connection

router = APIRouter(prefix="/advisors", tags=["Advisors"])


TaskStatus = Literal["TO_DO", "IN_PROGRESS", "IN_REVIEW", "COMPLETED"]
TaskCategory = Literal["Presentations", "Follow-ups"]
TaskPriority = Literal["Low", "Medium", "High"]


class TaskUpdate(BaseModel):
    status: TaskStatus | None = None
    category: TaskCategory | None = None
    priority: TaskPriority | None = None

    @model_validator(mode="after")
    def require_update(self):
        if not self.model_fields_set:
            raise ValueError("At least one task field must be provided.")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Task fields cannot be null.")
        return self


class TaskCreate(BaseModel):
    taskTitle: str = Field(min_length=1, max_length=255)
    dueDate: date
    clientId: int | None = None
    category: TaskCategory = "Presentations"
    priority: TaskPriority = "Medium"

    @field_validator("taskTitle")
    @classmethod
    def validate_task_title(cls, value: str) -> str:
        title = value.strip()
        if not title:
            raise ValueError("Task title is required")
        return title


# 1. Fetch Tasks for a Specific Advisor
@router.get("/{advisor_id}/tasks")
def get_advisor_tasks(
    advisor_id: int,
    client_id: int | None = None,
    category: TaskCategory | Literal["Completed"] | None = None,
    advisor: dict[str, int] = Depends(get_current_advisor),
):
    if advisor_id != advisor["id"]:
        raise HTTPException(status_code=403, detail="Not authorized for this advisor.")

    query = """
        SELECT
            t.id,
            t.advisor_id AS "advisorId",
            t.task_title AS "taskTitle",
            t.due_date AS "dueDate",
            t.status,
            t.category,
            t.priority,
            t.created_at AS "createdAt",
            t.client_id AS "clientId",
            c.name AS "clientName"
        FROM t_tasks t
        LEFT JOIN t_clients c ON t.client_id = c.id
        WHERE t.advisor_id = %(advisor_id)s
          AND (%(client_id)s::BIGINT IS NULL OR t.client_id = %(client_id)s)
          AND (
              %(category)s::TEXT IS NULL
              OR (%(category)s::TEXT = 'Completed' AND t.status = 'COMPLETED')
              OR t.category = %(category)s
          )
        ORDER BY t.due_date ASC;
    """
    try:
        with (
            get_connection(str(advisor_id), "Advisor") as conn,
            conn.cursor(row_factory=dict_row) as cur,
        ):
            cur.execute(
                query,
                {
                    "advisor_id": advisor_id,
                    "client_id": client_id,
                    "category": category,
                },
            )
            return cur.fetchall()
    except PsycopgError:
        raise HTTPException(
            status_code=500,
            detail="An internal database error occurred. Please try again later.",
        )


@router.post("/{advisor_id}/tasks", status_code=201)
def create_advisor_task(
    advisor_id: int,
    body: TaskCreate,
    advisor: dict[str, int] = Depends(get_current_advisor),
):
    if advisor_id != advisor["id"]:
        raise HTTPException(status_code=403, detail="Not authorized for this advisor.")

    query = """
        WITH inserted AS (
            INSERT INTO t_tasks (
                advisor_id, client_id, task_title, due_date, category, priority
            )
            SELECT %s, %s, %s, %s, %s, %s
            WHERE %s::BIGINT IS NULL OR EXISTS (
                SELECT 1
                FROM t_clients
                WHERE id = %s AND advisor_id = %s
            )
            RETURNING id, advisor_id, client_id, task_title, due_date, status,
                      category, priority, created_at
        )
        SELECT
            inserted.id,
            inserted.advisor_id AS "advisorId",
            inserted.task_title AS "taskTitle",
            inserted.due_date AS "dueDate",
            inserted.status,
            inserted.category,
            inserted.priority,
            inserted.created_at AS "createdAt",
            inserted.client_id AS "clientId",
            t_clients.name AS "clientName"
        FROM inserted
        LEFT JOIN t_clients ON t_clients.id = inserted.client_id;
    """
    try:
        with get_connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                query,
                (
                    advisor_id,
                    body.clientId,
                    body.taskTitle,
                    body.dueDate,
                    body.category,
                    body.priority,
                    body.clientId,
                    body.clientId,
                    advisor_id,
                ),
            )
            created_task = cur.fetchone()
            conn.commit()
    except PsycopgError:
        raise HTTPException(
            status_code=500,
            detail="An internal database error occurred. Please try again later.",
        )

    if not created_task:
        raise HTTPException(status_code=404, detail="Client not found for advisor")

    return created_task


@router.patch("/tasks/{task_id}")
def update_task_status(
    task_id: int,
    body: TaskUpdate,
    advisor: dict[str, int] = Depends(get_current_advisor),
):
    updates = body.model_dump(exclude_unset=True)
    assignments = ", ".join(f"{field} = %s" for field in updates)
    query = f"""
        UPDATE t_tasks
        SET {assignments}
        WHERE id = %s AND advisor_id = %s
        RETURNING id, advisor_id AS "advisorId", task_title AS "taskTitle",
                  due_date AS "dueDate", status, category, priority,
                  created_at AS "createdAt", client_id AS "clientId";
    """
    try:
        with get_connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (*updates.values(), task_id, advisor["id"]))
            updated_task = cur.fetchone()
            conn.commit()
    except PsycopgError:
        raise HTTPException(
            status_code=500,
            detail="An internal database error occurred. Please try again later.",
        )

    if not updated_task:
        raise HTTPException(status_code=404, detail="Task not found")

    return updated_task


# 2. Fetch Schedule/Consultations for a Specific Advisor (JOINing with Clients)
@router.get("/{advisor_id}/schedule")
def get_advisor_schedule(advisor_id: int):
    query = """
        SELECT
            c.id,
            c.meeting_time AS "time",
            c.duration,
            cl.name AS "clientName",
            cl.id AS "clientId",
            c.category,
            c.agenda,
            c.completion_status AS "completionStatus",
            c.location_or_platform AS "locationOrPlatform"
        FROM t_consultations c
        JOIN t_clients cl ON c.client_id = cl.id
        WHERE c.advisor_id = %s
        ORDER BY c.meeting_time ASC;
    """
    try:
        with get_connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (advisor_id,))
            return cur.fetchall()
    except PsycopgError as e:
        raise HTTPException(status_code=500, detail=str(e))


# 3. Fetch Clients assigned to a Specific Advisor
@router.get("/{advisor_id}/clients")
def get_advisor_clients(advisor_id: int):
    query = """
        SELECT
            id,
            name,
            phone_number AS "phoneNumber",
            email,
            address,
            age,
            occupation,
            timeline::text AS "timeline",
            advisor_id AS "advisorId",
            created_at AS "createdAt",
            updated_at AS "updated_at"
        FROM t_clients
        WHERE advisor_id = %s
        ORDER BY name ASC;
    """
    try:
        with get_connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, (advisor_id,))
            return cur.fetchall()
    except PsycopgError as e:
        raise HTTPException(status_code=500, detail=str(e))
