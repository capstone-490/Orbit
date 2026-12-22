# 50% or more AI-generated code
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.exception_handlers import register_domain_exception_handlers
from app.api.v2.routers import clients as clients_router
from app.dependencies.authentication import AuthPrincipal, get_current_principal
from app.dependencies.uow import get_clock, get_timeline_service
from app.domain.entities import Client, Meeting, Note, Task
from app.domain.enums import (
    ClientStatus,
    MeetingCompletionStatus,
    OnboardingStage,
    TaskStatus,
    TaskType,
)
from app.domain.exceptions import ClientNotFoundError
from app.domain.structs import MeetingListItem, TaskListItem, TimeWindow
from app.services.timeline import TimelineService

ORG_ID = UUID("11111111-1111-4111-8111-111111111111")
SUB_ID = UUID("22222222-2222-4222-8222-222222222222")
CLIENT_ID = UUID("33333333-3333-4333-8333-333333333333")
MEM_ID = UUID("44444444-4444-4444-8444-444444444444")
OTHER_MEM_ID = UUID("99999999-9999-4999-8999-999999999999")
BASE = datetime(2026, 11, 1, 12, 0, tzinfo=UTC)
NOW = BASE + timedelta(days=30)

PRINCIPAL = AuthPrincipal(
    identity_id=UUID("55555555-5555-4555-8555-555555555555"),
    organization_id=ORG_ID,
    subscription_id=SUB_ID,
    membership_id=MEM_ID,
    email="advisor@example.com",
)


# ---------- builders ----------


def make_client(**overrides: Any) -> Client:
    data: dict[str, Any] = {
        "id": CLIENT_ID,
        "organization_id": ORG_ID,
        "subscription_id": SUB_ID,
        "display_name": "Alice Client",
        "primary_advisor_membership_id": MEM_ID,
        "status": ClientStatus.ACTIVE,
    }
    data.update(overrides)
    return Client(**data)


def make_note(title: str, at: datetime, **overrides: Any) -> Note:
    data: dict[str, Any] = {
        "id": uuid4(),
        "organization_id": ORG_ID,
        "subscription_id": SUB_ID,
        "client_id": CLIENT_ID,
        "title": title,
        "content": f"{title} content",
        "author_membership_id": MEM_ID,
        "created_at": at,
        "updated_at": at,
    }
    data.update(overrides)
    return Note(**data)


def make_meeting(title: str, at: datetime, **overrides: Any) -> MeetingListItem:
    data: dict[str, Any] = {
        "id": uuid4(),
        "organization_id": ORG_ID,
        "subscription_id": SUB_ID,
        "title": title,
        "scheduled_window": TimeWindow(start_at=at, end_at=at + timedelta(minutes=30)),
        "client_id": CLIENT_ID,
        "advisor_membership_id": MEM_ID,
        "organizer_membership_id": MEM_ID,
        "completion_status": MeetingCompletionStatus.COMPLETED,
    }
    data.update(overrides)
    return MeetingListItem(meeting=Meeting(**data))


def make_task(title: str, at: datetime, **overrides: Any) -> TaskListItem:
    data: dict[str, Any] = {
        "id": uuid4(),
        "organization_id": ORG_ID,
        "subscription_id": SUB_ID,
        "title": title,
        "client_id": CLIENT_ID,
        "advisor_membership_id": MEM_ID,
        "task_type": TaskType.GENERAL,
        "task_status": TaskStatus.TODO,
        "created_at": at,
    }
    data.update(overrides)
    return TaskListItem(task=Task(**data))


def make_follow_up(title: str, at: datetime) -> TaskListItem:
    return make_task(
        title,
        at,
        task_type=TaskType.FOLLOW_UP,
        onboarding_stage=OnboardingStage.FINANCIAL_PLAN,
        due_at=at + timedelta(days=7),
    )


# ---------- fixtures ----------


@pytest.fixture
def mock_uow() -> MagicMock:
    uow = MagicMock()
    uow.__aenter__ = AsyncMock(return_value=uow)
    uow.__aexit__ = AsyncMock(return_value=None)
    uow.set_tenant_context = AsyncMock()
    uow.clients = MagicMock(get_by_id=AsyncMock(return_value=make_client()))
    uow.notes = MagicMock(list_by_client=AsyncMock(return_value=[]))
    uow.meetings = MagicMock(list_for_advisor=AsyncMock(return_value=[]))
    uow.tasks = MagicMock(list_for_advisor=AsyncMock(return_value=[]))
    return uow


@pytest.fixture
def service(mock_uow: MagicMock) -> TimelineService:
    return TimelineService(mock_uow)


@pytest.fixture
def seeded(mock_uow: MagicMock) -> MagicMock:
    """One of each kind, at different times (day offsets from BASE)."""
    mock_uow.notes.list_by_client.return_value = [
        make_note("KYC note", BASE + timedelta(days=3))
    ]
    mock_uow.meetings.list_for_advisor.return_value = [
        make_meeting("Intro meeting", BASE + timedelta(days=1))
    ]
    mock_uow.tasks.list_for_advisor.return_value = [
        make_task("Collect statements", BASE + timedelta(days=2)),
        make_follow_up("Call back re: plan", BASE + timedelta(days=4)),
    ]
    return mock_uow


# ---------- ordering ----------


async def test_timeline_merges_all_kinds_newest_first(service, seeded):
    items = await service.get_client_timeline(PRINCIPAL, client_id=CLIENT_ID)

    assert [i.title for i in items] == [
        "Call back re: plan",  # day 4
        "KYC note",  # day 3
        "Collect statements",  # day 2
        "Intro meeting",  # day 1
    ]
    assert [i.kind for i in items] == ["follow_up", "note", "task", "meeting"]


async def test_completed_task_uses_completed_at(service, mock_uow):
    mock_uow.tasks.list_for_advisor.return_value = [
        make_task(
            "Old but just finished",
            BASE,
            task_status=TaskStatus.COMPLETED,
            completed_at=BASE + timedelta(days=10),
        )
    ]
    mock_uow.notes.list_by_client.return_value = [
        make_note("Middle", BASE + timedelta(days=5))
    ]

    items = await service.get_client_timeline(PRINCIPAL, client_id=CLIENT_ID)

    assert [i.title for i in items] == ["Old but just finished", "Middle"]
    assert items[0].occurred_at == BASE + timedelta(days=10)


async def test_limit_is_applied_after_sorting(service, seeded):
    items = await service.get_client_timeline(PRINCIPAL, client_id=CLIENT_ID, limit=2)

    assert [i.title for i in items] == ["Call back re: plan", "KYC note"]


async def test_repos_are_asked_for_newest_first(service, seeded):
    await service.get_client_timeline(PRINCIPAL, client_id=CLIENT_ID, now=NOW)

    meeting_kwargs = seeded.meetings.list_for_advisor.await_args.kwargs
    assert meeting_kwargs["end_before"] == NOW  # upcoming meetings are excluded
    assert meeting_kwargs["newest_first"] is True
    assert seeded.tasks.list_for_advisor.await_args.kwargs["newest_first"] is True


async def test_upcoming_meetings_are_excluded(service, mock_uow):
    await service.get_client_timeline(PRINCIPAL, client_id=CLIENT_ID, now=NOW)

    kwargs = mock_uow.meetings.list_for_advisor.await_args.kwargs
    assert kwargs["end_before"] == NOW
    assert kwargs["start_after"] is None


async def test_note_summary_is_not_truncated(service, mock_uow):
    long_content = "x" * 300 + " annuity"
    mock_uow.notes.list_by_client.return_value = [
        make_note("Long note", BASE, content=long_content)
    ]

    items = await service.get_client_timeline(
        PRINCIPAL, client_id=CLIENT_ID, type_filter="notes"
    )

    assert items[0].summary == long_content


# ---------- filters ----------


async def test_filter_meetings_only(service, seeded):
    items = await service.get_client_timeline(
        PRINCIPAL, client_id=CLIENT_ID, type_filter="meetings"
    )

    assert {i.kind for i in items} == {"meeting"}
    seeded.notes.list_by_client.assert_not_awaited()
    seeded.tasks.list_for_advisor.assert_not_awaited()


async def test_filter_notes_includes_follow_ups(service, seeded):
    items = await service.get_client_timeline(
        PRINCIPAL, client_id=CLIENT_ID, type_filter="notes"
    )

    assert [i.kind for i in items] == ["follow_up", "note"]
    seeded.meetings.list_for_advisor.assert_not_awaited()


async def test_filter_notes_only_queries_follow_up_tasks(service, seeded):
    await service.get_client_timeline(
        PRINCIPAL, client_id=CLIENT_ID, type_filter="notes"
    )

    assert (
        seeded.tasks.list_for_advisor.await_args.kwargs["task_type"]
        == TaskType.FOLLOW_UP
    )


async def test_filter_tasks_excludes_follow_ups(service, seeded):
    items = await service.get_client_timeline(
        PRINCIPAL, client_id=CLIENT_ID, type_filter="tasks"
    )

    assert [i.title for i in items] == ["Collect statements"]
    assert {i.kind for i in items} == {"task"}


# ---------- empty / scoping ----------


async def test_empty_client_returns_empty_list(service, mock_uow):
    items = await service.get_client_timeline(PRINCIPAL, client_id=CLIENT_ID)

    assert items == []


async def test_repos_are_scoped_to_client_and_advisor(service, seeded):
    await service.get_client_timeline(PRINCIPAL, client_id=CLIENT_ID)

    assert seeded.notes.list_by_client.await_args.args[2] == CLIENT_ID
    assert (
        seeded.notes.list_by_client.await_args.kwargs["advisor_membership_id"] == MEM_ID
    )
    assert seeded.meetings.list_for_advisor.await_args.args[2] == MEM_ID
    assert seeded.meetings.list_for_advisor.await_args.kwargs["client_id"] == CLIENT_ID
    assert seeded.tasks.list_for_advisor.await_args.kwargs["client_id"] == CLIENT_ID


async def test_other_advisors_client_raises_not_found(service, seeded):
    seeded.clients.get_by_id.return_value = make_client(
        primary_advisor_membership_id=OTHER_MEM_ID
    )

    with pytest.raises(ClientNotFoundError):
        await service.get_client_timeline(PRINCIPAL, client_id=CLIENT_ID)

    seeded.notes.list_by_client.assert_not_awaited()
    seeded.meetings.list_for_advisor.assert_not_awaited()
    seeded.tasks.list_for_advisor.assert_not_awaited()


async def test_missing_client_raises_not_found(service, mock_uow):
    mock_uow.clients.get_by_id.return_value = None

    with pytest.raises(ClientNotFoundError):
        await service.get_client_timeline(PRINCIPAL, client_id=CLIENT_ID)


# ---------- HTTP route ----------


@pytest.fixture
def http(mock_uow: MagicMock) -> TestClient:
    app = FastAPI()
    register_domain_exception_handlers(app)
    app.include_router(clients_router.router, prefix="/api/v2")
    app.dependency_overrides[get_current_principal] = lambda: PRINCIPAL
    app.dependency_overrides[get_timeline_service] = lambda: TimelineService(mock_uow)
    app.dependency_overrides[get_clock] = lambda: NOW
    return TestClient(app)


def test_route_passes_clock_as_meeting_cutoff(http, seeded):
    http.get(f"/api/v2/clients/{CLIENT_ID}/timeline")

    assert seeded.meetings.list_for_advisor.await_args.kwargs["end_before"] == NOW


def test_route_returns_sorted_items(http, seeded):
    res = http.get(f"/api/v2/clients/{CLIENT_ID}/timeline")

    assert res.status_code == 200
    body = res.json()
    assert [i["kind"] for i in body] == ["follow_up", "note", "task", "meeting"]
    assert set(body[0]) >= {"id", "kind", "title", "occurred_at", "status"}


def test_route_passes_type_filter(http, seeded):
    res = http.get(f"/api/v2/clients/{CLIENT_ID}/timeline", params={"type": "meetings"})

    assert res.status_code == 200
    assert [i["kind"] for i in res.json()] == ["meeting"]


def test_route_rejects_unknown_type(http, seeded):
    res = http.get(f"/api/v2/clients/{CLIENT_ID}/timeline", params={"type": "emails"})

    assert res.status_code == 422


def test_route_other_advisor_gets_404(http, seeded):
    seeded.clients.get_by_id.return_value = make_client(
        primary_advisor_membership_id=OTHER_MEM_ID
    )

    res = http.get(f"/api/v2/clients/{CLIENT_ID}/timeline")

    assert res.status_code == 404
