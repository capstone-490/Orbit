from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import pytest
from pydantic import ValidationError

import app.services.tasks as tasks_module
from app.api.v2.schemas.tasks import TaskCreateRequest, TaskUpdateRequest
from app.dependencies.authentication import AuthPrincipal
from app.domain.entities import AdvisorProfile, Client, Meeting, Task
from app.domain.enums import (
    ClientStatus,
    MeetingCompletionStatus,
    OnboardingStage,
    TaskCategory,
    TaskPriority,
    TaskStatus,
    TaskType,
)
from app.domain.exceptions import (
    ClientNotFoundError,
    ConcurrencyConflictError,
    MeetingNotFoundError,
    TaskNotFoundError,
    ValidationDomainError,
)
from app.domain.structs import PriorityActionCandidate, TaskListItem, TimeWindow
from app.services.ai_gateway import AIGateway
from app.services.tasks import TaskService

ORG_ID = UUID("11111111-1111-4111-8111-111111111111")
SUB_ID = UUID("22222222-2222-4222-8222-222222222222")
CLIENT_ID = UUID("33333333-3333-4333-8333-333333333333")
MEM_ID = UUID("44444444-4444-4444-8444-444444444444")
OTHER_MEM_ID = UUID("99999999-9999-4999-8999-999999999999")
MEETING_ID = UUID("66666666-6666-4666-8666-666666666666")
TASK_ID = UUID("88888888-8888-4888-8888-888888888888")

NOW = datetime(2026, 11, 25, 15, 0, tzinfo=UTC)

PRINCIPAL = AuthPrincipal(
    identity_id=UUID("55555555-5555-4555-8555-555555555555"),
    organization_id=ORG_ID,
    subscription_id=SUB_ID,
    membership_id=MEM_ID,
    email="advisor@example.com",
)


def _make_client(**overrides: Any) -> Client:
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


def _make_meeting(**overrides: Any) -> Meeting:
    data: dict[str, Any] = {
        "id": MEETING_ID,
        "organization_id": ORG_ID,
        "subscription_id": SUB_ID,
        "advisor_membership_id": MEM_ID,
        "organizer_membership_id": MEM_ID,
        "client_id": CLIENT_ID,
        "title": "Annual Review",
        "scheduled_window": TimeWindow(
            NOW + timedelta(days=1), NOW + timedelta(days=1, hours=1)
        ),
    }
    data.update(overrides)
    return Meeting(**data)


def _make_mask(**overrides: Any) -> Task:
    data: dict[str, Any] = {
        "id": TASK_ID,
        "organization_id": ORG_ID,
        "subscription_id": SUB_ID,
        "advisor_membership_id": MEM_ID,
        "assignee_membership_id": MEM_ID,
        "client_id": CLIENT_ID,
        "task_type": TaskType.FOLLOW_UP,
        "title": "Send RRSP proposal",
        "description": "Attach 2026 contribution table",
        "priority": TaskPriority.HIGH,
        "onboarding_stage": OnboardingStage.FINANCIAL_PLAN,
        "due_at": NOW + timedelta(days=1),
        "task_status": TaskStatus.TODO,
        "version": 1,
    }
    data.update(overrides)
    return Task(**data)


@pytest.fixture
def mock_uow() -> MagicMock:
    uow = MagicMock()
    uow.__aenter__ = AsyncMock(return_value=uow)
    uow.__aexit__ = AsyncMock(return_value=None)
    uow.set_tenant_context = AsyncMock()
    uow.commit = AsyncMock()
    uow.clients = MagicMock(
        get_by_id=AsyncMock(return_value=_make_client()),
        save=AsyncMock(),
    )
    uow.meetings = MagicMock(get_by_id=AsyncMock(return_value=_make_meeting()))
    uow.advisors = MagicMock(
        get_by_membership_id=AsyncMock(
            return_value=AdvisorProfile(
                id=UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"),
                organization_id=ORG_ID,
                membership_id=MEM_ID,
                display_name="Advisor A",
                timezone="America/Toronto",
            )
        )
    )
    uow.tasks = MagicMock(
        get_by_id=AsyncMock(return_value=None),
        list_for_advisor=AsyncMock(return_value=[]),
        list_priority_action_candidates=AsyncMock(return_value=[]),
        add=AsyncMock(),
        save=AsyncMock(),
    )
    uow.outbox = MagicMock(
        enqueue_tuple_upserts=AsyncMock(),
        enqueue_tuple_revocations=AsyncMock(),
    )
    return uow


@pytest.fixture
def service(mock_uow: MagicMock) -> TaskService:
    return TaskService(mock_uow)


# --- Basic Cases ---


@pytest.mark.asyncio
async def test_list_and_get_task_scope_to_principal(
    service: TaskService,
    mock_uow: MagicMock,
):
    task = _make_mask()
    list_item = TaskListItem(task=task, client_display_name="Alice Client")
    mock_uow.tasks.list_for_advisor.return_value = [list_item]
    mock_uow.tasks.get_by_id.return_value = task

    listed = await service.list_tasks(
        PRINCIPAL, client_id=CLIENT_ID, task_type=TaskType.FOLLOW_UP
    )
    fetched = await service.get_task(PRINCIPAL, task_id=TASK_ID)

    assert listed == [list_item]
    assert fetched is task
    mock_uow.set_tenant_context.assert_awaited_with(
        ORG_ID, actor_id=MEM_ID, actor_type="membership"
    )
    mock_uow.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_task_persists_updates_client_contact_and_enqueues_tuples(
    service: TaskService,
    mock_uow: MagicMock,
):
    client = _make_client(last_contacted_at=None)
    mock_uow.clients.get_by_id.return_value = client

    created = await service.create_task(
        PRINCIPAL,
        title="  Follow up on tax docs  ",
        task_type=TaskType.FOLLOW_UP,
        client_id=CLIENT_ID,
        meeting_id=MEETING_ID,
        priority=TaskPriority.HIGH,
        onboarding_stage=OnboardingStage.TAX_EDUCATION,
        due_at=NOW + timedelta(days=1),
        last_contacted_at=NOW,
        now=NOW,
    )

    assert created.title == "Follow up on tax docs"
    assert created.advisor_membership_id == MEM_ID
    assert created.onboarding_stage == OnboardingStage.TAX_EDUCATION
    assert client.last_contacted_at == NOW
    mock_uow.tasks.add.assert_awaited_once_with(created)
    mock_uow.clients.save.assert_awaited_once_with(client)
    mock_uow.outbox.enqueue_tuple_upserts.assert_awaited_once()
    mock_uow.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_update_and_delete_task_tracks_completion_and_version(
    service: TaskService,
    mock_uow: MagicMock,
):
    task = _make_mask(version=2)
    mock_uow.tasks.get_by_id.return_value = task

    updated = await service.update_task(
        PRINCIPAL,
        task_id=TASK_ID,
        task_status=TaskStatus.COMPLETED,
        expected_version=2,
        now=NOW,
    )
    assert updated.task_status == TaskStatus.COMPLETED
    assert updated.completed_at == NOW
    assert updated.description == "Attach 2026 contribution table"  # UNSET preserved
    mock_uow.tasks.save.assert_awaited_with(task, expected_version=2)

    await service.delete_task(PRINCIPAL, task_id=TASK_ID, now=NOW)
    assert task.deleted_at == NOW
    mock_uow.outbox.enqueue_tuple_revocations.assert_awaited_once()
    assert mock_uow.commit.await_count == 2


@pytest.mark.asyncio
async def test_priority_actions_rank_in_advisor_timezone_and_strip_pii_for_ai(
    service: TaskService,
    mock_uow: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
):
    overdue_id = UUID("00000000-0000-4000-8000-000000000001")
    due_soon_id = UUID("00000000-0000-4000-8000-000000000002")
    mock_uow.tasks.list_priority_action_candidates.return_value = [
        PriorityActionCandidate(
            task_id=due_soon_id,
            client_id=CLIENT_ID,
            client_name="Alice SecretName",
            title="Review insurance",
            onboarding_stage=OnboardingStage.INSURANCE_EDUCATION,
            due_at=NOW + timedelta(days=1),
            priority=TaskPriority.MEDIUM,
            task_status=TaskStatus.TODO,
        ),
        PriorityActionCandidate(
            task_id=overdue_id,
            client_id=CLIENT_ID,
            client_name="Alice SecretName",
            title="Collect signed KYC",
            onboarding_stage=OnboardingStage.CORPORATE_INTRODUCTION,
            due_at=NOW - timedelta(days=2),
            priority=TaskPriority.LOW,
            task_status=TaskStatus.IN_PROGRESS,
        ),
    ]

    ranked = await service.list_priority_actions(PRINCIPAL, now=NOW)
    assert [a.task_id for a in ranked] == [overdue_id, due_soon_id]
    assert ranked[0].urgency == "overdue"
    assert ranked[1].urgency == "due_soon"

    captured: list[dict] = []

    class StubChatProvider:
        name = "stub"
        model = "stub-model"

        def complete(
            self, messages: list[dict], timeout: float, json_mode: bool = False
        ) -> str:
            captured.extend(json.loads(messages[1]["content"]))
            return json.dumps(
                {
                    "suggestions": [
                        {
                            "follow_up_id": str(overdue_id),
                            "text": "Call client for KYC.",
                        }
                    ]
                }
            )

    monkeypatch.setattr(
        tasks_module, "get_ai_gateway", lambda: AIGateway([StubChatProvider()])
    )

    result = await service.get_priority_action_suggestions(PRINCIPAL, now=NOW)
    assert result["status"] == "available"
    assert len(result["suggestions"]) == 1
    assert all("client_name" not in item for item in captured)
    assert all("Alice SecretName" not in str(item) for item in captured)


# --- Edge Cases ---


@pytest.mark.asyncio
async def test_update_task_reopening_clears_completed_at_and_explicit_none_clears_fields(
    service: TaskService,
    mock_uow: MagicMock,
):
    task = _make_mask(
        task_type=TaskType.GENERAL,
        task_status=TaskStatus.COMPLETED,
        completed_at=NOW,
    )
    mock_uow.tasks.get_by_id.return_value = task

    await service.update_task(
        PRINCIPAL,
        task_id=TASK_ID,
        task_status=TaskStatus.IN_PROGRESS,
        description=None,
        onboarding_stage=None,
        now=NOW,
    )

    assert task.task_status == TaskStatus.IN_PROGRESS
    assert task.completed_at is None
    assert task.description is None
    assert task.onboarding_stage is None
    mock_uow.commit.assert_awaited_once()


# --- Failure Cases ---


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "returned_task",
    [None, _make_mask(advisor_membership_id=OTHER_MEM_ID)],
    ids=["missing", "other_advisor"],
)
async def test_inaccessible_task_raises_not_found_without_mutating(
    service: TaskService,
    mock_uow: MagicMock,
    returned_task: Task | None,
):
    mock_uow.tasks.get_by_id.return_value = returned_task

    with pytest.raises(TaskNotFoundError):
        await service.get_task(PRINCIPAL, task_id=TASK_ID)
    with pytest.raises(TaskNotFoundError):
        await service.update_task(PRINCIPAL, task_id=TASK_ID, title="X", now=NOW)
    with pytest.raises(TaskNotFoundError):
        await service.delete_task(PRINCIPAL, task_id=TASK_ID, now=NOW)

    mock_uow.tasks.save.assert_not_awaited()
    mock_uow.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_task_rejects_inaccessible_client_or_meeting(
    service: TaskService,
    mock_uow: MagicMock,
):
    mock_uow.clients.get_by_id.return_value = None
    with pytest.raises(ClientNotFoundError):
        await service.create_task(
            PRINCIPAL, title="Orphan", client_id=CLIENT_ID, now=NOW
        )

    mock_uow.clients.get_by_id.return_value = _make_client()
    mock_uow.meetings.get_by_id.return_value = None
    with pytest.raises(MeetingNotFoundError):
        await service.create_task(
            PRINCIPAL, title="Bad Meeting", meeting_id=MEETING_ID, now=NOW
        )

    mock_uow.tasks.add.assert_not_awaited()
    mock_uow.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_update_task_meeting_link_clears_and_enqueues_revocation(
    service: TaskService,
    mock_uow: MagicMock,
) -> None:
    task = _make_mask(meeting_id=MEETING_ID)
    mock_uow.tasks.get_by_id.return_value = task

    updated = await service.update_task(
        PRINCIPAL,
        task_id=TASK_ID,
        meeting_id=None,
        now=NOW,
    )

    assert updated.meeting_id is None
    mock_uow.outbox.enqueue_tuple_revocations.assert_awaited_once()
    mock_uow.outbox.enqueue_tuple_upserts.assert_not_awaited()


@pytest.mark.asyncio
async def test_update_task_meeting_link_adds_and_enqueues_upsert(
    service: TaskService,
    mock_uow: MagicMock,
) -> None:
    task = _make_mask(meeting_id=None)
    mock_uow.tasks.get_by_id.return_value = task
    mock_uow.meetings.get_by_id.return_value = _make_meeting()

    updated = await service.update_task(
        PRINCIPAL,
        task_id=TASK_ID,
        meeting_id=MEETING_ID,
        now=NOW,
    )

    assert updated.meeting_id == MEETING_ID
    mock_uow.outbox.enqueue_tuple_upserts.assert_awaited_once()
    mock_uow.outbox.enqueue_tuple_revocations.assert_not_awaited()


@pytest.mark.asyncio
async def test_update_task_rejects_invalid_meeting_link_value(
    service: TaskService,
    mock_uow: MagicMock,
) -> None:
    mock_uow.tasks.get_by_id.return_value = _make_mask(meeting_id=None)

    with pytest.raises(ValidationDomainError, match="UUID or null"):
        await service.update_task(
            PRINCIPAL,
            task_id=TASK_ID,
            meeting_id="not-a-uuid",
            now=NOW,
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("meeting", "match"),
    [
        (
            _make_meeting(
                completion_status=MeetingCompletionStatus.CANCELLED,
                is_busy=False,
            ),
            "upcoming meeting",
        ),
        (
            _make_meeting(
                scheduled_window=TimeWindow(
                    NOW - timedelta(days=2),
                    NOW - timedelta(days=1),
                )
            ),
            "upcoming meeting",
        ),
    ],
)
async def test_update_task_rejects_not_upcoming_meeting(
    service: TaskService,
    mock_uow: MagicMock,
    meeting: Meeting,
    match: str,
) -> None:
    mock_uow.tasks.get_by_id.return_value = _make_mask(meeting_id=None)
    mock_uow.meetings.get_by_id.return_value = meeting

    with pytest.raises(ValidationDomainError, match=match):
        await service.update_task(
            PRINCIPAL,
            task_id=TASK_ID,
            meeting_id=MEETING_ID,
            now=NOW,
        )


@pytest.mark.asyncio
async def test_task_meeting_link_requires_the_tasks_client(
    service: TaskService,
    mock_uow: MagicMock,
):
    mock_uow.meetings.get_by_id.return_value = _make_meeting(
        client_id=UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
    )

    with pytest.raises(ValidationDomainError, match="only be linked"):
        await service.create_task(
            PRINCIPAL,
            title="Wrong client meeting",
            client_id=CLIENT_ID,
            meeting_id=MEETING_ID,
            now=NOW,
        )

    task = _make_mask(meeting_id=MEETING_ID)
    mock_uow.tasks.get_by_id.return_value = task
    mock_uow.meetings.get_by_id.return_value = _make_meeting()
    updated = await service.update_task(
        PRINCIPAL,
        task_id=TASK_ID,
        meeting_id=MEETING_ID,
        now=NOW,
    )
    assert updated.meeting_id == MEETING_ID
    mock_uow.tasks.save.assert_awaited_once()


@pytest.mark.asyncio
async def test_create_follow_up_without_client_or_due_at_raises_validation_error(
    service: TaskService,
    mock_uow: MagicMock,
):
    with pytest.raises(ValidationDomainError, match="Follow-up"):
        await service.create_task(
            PRINCIPAL,
            title="Missing due date",
            task_type=TaskType.FOLLOW_UP,
            client_id=CLIENT_ID,
            due_at=None,
            now=NOW,
        )

    mock_uow.tasks.add.assert_not_awaited()
    mock_uow.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_update_task_propagates_concurrency_conflict_without_committing(
    service: TaskService,
    mock_uow: MagicMock,
):
    mock_uow.tasks.get_by_id.return_value = _make_mask(version=3)
    mock_uow.tasks.save.side_effect = ConcurrencyConflictError("stale version")

    with pytest.raises(ConcurrencyConflictError):
        await service.update_task(
            PRINCIPAL,
            task_id=TASK_ID,
            title="Stale Edit",
            expected_version=2,
            now=NOW,
        )

    mock_uow.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_list_tasks_forwards_category_filter(
    service: TaskService,
    mock_uow: MagicMock,
):
    task = _make_mask(category=TaskCategory.FOLLOW_UPS)
    item = TaskListItem(task=task, client_display_name="Alice Client")
    mock_uow.tasks.list_for_advisor.return_value = [item]

    listed = await service.list_tasks(
        PRINCIPAL,
        client_id=CLIENT_ID,
        category=TaskCategory.FOLLOW_UPS,
    )

    assert listed == [item]
    mock_uow.tasks.list_for_advisor.assert_awaited_once_with(
        ORG_ID,
        SUB_ID,
        MEM_ID,
        client_id=CLIENT_ID,
        task_type=None,
        category=TaskCategory.FOLLOW_UPS,
        task_status=None,
        priority=None,
        limit=50,
        offset=0,
    )


@pytest.mark.asyncio
async def test_create_and_update_task_category(
    service: TaskService,
    mock_uow: MagicMock,
):
    default_task = await service.create_task(
        PRINCIPAL,
        title="Prepare deck",
        now=NOW,
    )
    assert default_task.category == TaskCategory.PRESENTATIONS

    follow_up_cat_task = await service.create_task(
        PRINCIPAL,
        title="Call back client",
        category=TaskCategory.FOLLOW_UPS,
        now=NOW,
    )
    assert follow_up_cat_task.category == TaskCategory.FOLLOW_UPS

    mock_uow.tasks.get_by_id.return_value = default_task
    updated = await service.update_task(
        PRINCIPAL,
        task_id=default_task.id,
        category=TaskCategory.FOLLOW_UPS,
        priority=TaskPriority.HIGH,
        now=NOW,
    )
    assert updated.category == TaskCategory.FOLLOW_UPS
    assert updated.priority == TaskPriority.HIGH


def test_task_category_schema_defaults_and_rejects_invalid_or_null():
    created = TaskCreateRequest(title="Deck prep")
    assert created.category == TaskCategory.PRESENTATIONS

    with pytest.raises(ValidationError):
        TaskCreateRequest(title="Deck prep", category="invalid")  # type: ignore[arg-type]

    with pytest.raises(ValidationError, match="cannot be null"):
        TaskUpdateRequest(category=None)
