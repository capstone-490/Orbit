from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import pytest
from sqlalchemy.dialects import postgresql

from app.domain.enums import TaskCategory, TaskPriority, TaskStatus, TaskType
from app.infrastructure.repositories.task import SqlAlchemyTaskRepository

ORG_ID = UUID("11111111-1111-4111-8111-111111111111")
SUB_ID = UUID("22222222-2222-4222-8222-222222222222")
MEM_ID = UUID("44444444-4444-4444-8444-444444444444")
MEETING_ID = UUID("66666666-6666-4666-8666-666666666666")
TASK_ID = UUID("88888888-8888-4888-8888-888888888888")
NOW = datetime(2026, 11, 25, 15, 0, tzinfo=UTC)


def _compile_pg(stmt) -> tuple[str, dict[str, object]]:
    compiled = stmt.compile(dialect=postgresql.dialect())
    return str(compiled), dict(compiled.params)


def _task_row() -> dict[str, object]:
    return {
        "id": TASK_ID,
        "organization_id": ORG_ID,
        "subscription_id": SUB_ID,
        "advisor_membership_id": MEM_ID,
        "folder_id": None,
        "client_id": None,
        "meeting_id": MEETING_ID,
        "task_type": TaskType.GENERAL.value,
        "category": TaskCategory.PRESENTATIONS.value,
        "title": "Prepare meeting materials",
        "description": None,
        "priority": TaskPriority.MEDIUM.value,
        "onboarding_stage": None,
        "due_at": None,
        "assignee_membership_id": MEM_ID,
        "assignee_agent_id": None,
        "assigned_at": NOW,
        "completed_at": None,
        "last_error": None,
        "task_status": TaskStatus.TODO.value,
        "version": 1,
        "created_at": NOW,
        "updated_at": NOW,
        "deleted_at": None,
    }


@pytest.fixture
def session() -> MagicMock:
    mock = MagicMock()
    mock.execute = AsyncMock()
    return mock


@pytest.fixture
def repo(session: MagicMock) -> SqlAlchemyTaskRepository:
    return SqlAlchemyTaskRepository(session)


@pytest.mark.asyncio
async def test_list_for_meeting_returns_linked_tasks(
    repo: SqlAlchemyTaskRepository,
    session: MagicMock,
) -> None:
    result = MagicMock()
    result.mappings.return_value.all.return_value = [_task_row()]
    session.execute.return_value = result

    tasks = await repo.list_for_meeting(ORG_ID, SUB_ID, MEM_ID, MEETING_ID)

    assert len(tasks) == 1
    assert tasks[0].meeting_id == MEETING_ID
    stmt = session.execute.await_args.args[0]
    sql, params = _compile_pg(stmt)
    assert "meeting_id" in sql
    assert MEETING_ID in params.values()


@pytest.mark.asyncio
async def test_clear_meeting_link_updates_only_matching_active_tasks(
    repo: SqlAlchemyTaskRepository,
    session: MagicMock,
) -> None:
    await repo.clear_meeting_link(ORG_ID, SUB_ID, MEM_ID, MEETING_ID)

    stmt = session.execute.await_args.args[0]
    sql, params = _compile_pg(stmt)
    assert "UPDATE tasks" in sql
    assert "meeting_id" in sql
    assert "deleted_at IS NULL" in sql
    assert MEETING_ID in params.values()
