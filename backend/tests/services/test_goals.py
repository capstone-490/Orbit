from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import pytest

from app.dependencies.authentication import AuthPrincipal
from app.domain.entities import Client, ClientGoal, GoalTypeOption
from app.domain.enums import ClientStatus, GoalDuration, GoalStatus
from app.domain.exceptions import (
    ClientNotFoundError,
    GoalNotFoundError,
    ValidationDomainError,
)
from app.services.goals import GoalService

ORG_ID = UUID("11111111-1111-4111-8111-111111111111")
SUB_ID = UUID("22222222-2222-4222-8222-222222222222")
CLIENT_ID = UUID("33333333-3333-4333-8333-333333333333")
MEM_ID = UUID("44444444-4444-4444-8444-444444444444")
OTHER_MEM_ID = UUID("99999999-9999-4999-8999-999999999999")
GOAL_ID = UUID("77777777-7777-4777-8777-777777777777")
NOW = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)

PRINCIPAL = AuthPrincipal(
    identity_id=UUID("55555555-5555-4555-8555-555555555555"),
    organization_id=ORG_ID,
    subscription_id=SUB_ID,
    membership_id=MEM_ID,
    email="advisor@example.com",
)

CATALOG = [
    GoalTypeOption(
        code="emergency_fund",
        name="Build Emergency Fund",
        duration=GoalDuration.SHORT_TERM,
        category="Savings",
    ),
    GoalTypeOption(
        code="retirement",
        name="Retirement Planning",
        duration=GoalDuration.LONG_TERM,
        category="Retirement",
    ),
]


def _make_client(advisor_id: UUID = MEM_ID) -> Client:
    return Client(
        id=CLIENT_ID,
        organization_id=ORG_ID,
        subscription_id=SUB_ID,
        display_name="Alice Client",
        primary_advisor_membership_id=advisor_id,
        status=ClientStatus.ACTIVE,
    )


def _make_goal() -> ClientGoal:
    return ClientGoal(
        id=GOAL_ID,
        organization_id=ORG_ID,
        subscription_id=SUB_ID,
        client_id=CLIENT_ID,
        name="Build Emergency Fund",
        duration=GoalDuration.SHORT_TERM,
        goal_type="emergency_fund",
        category="Savings",
    )


@pytest.fixture
def mock_uow() -> MagicMock:
    uow = MagicMock()
    uow.__aenter__ = AsyncMock(return_value=uow)
    uow.__aexit__ = AsyncMock(return_value=None)
    uow.set_tenant_context = AsyncMock()
    uow.commit = AsyncMock()
    uow.clients = MagicMock(get_by_id=AsyncMock(return_value=_make_client()))
    uow.goals = MagicMock(
        list_goal_types=AsyncMock(return_value=CATALOG),
        list_by_client=AsyncMock(return_value=[_make_goal()]),
        get_by_id=AsyncMock(return_value=_make_goal()),
        add_many=AsyncMock(),
        save=AsyncMock(),
    )
    return uow


@pytest.fixture
def service(mock_uow: MagicMock) -> GoalService:
    return GoalService(mock_uow)


@pytest.mark.asyncio
async def test_list_goal_types_and_client_goals(
    service: GoalService, mock_uow: MagicMock
) -> None:
    types = await service.list_goal_types(PRINCIPAL)
    goals = await service.list_for_client(PRINCIPAL, client_id=CLIENT_ID)

    assert types == CATALOG
    assert len(goals) == 1
    assert goals[0].id == GOAL_ID
    mock_uow.set_tenant_context.assert_awaited_with(
        ORG_ID, actor_id=MEM_ID, actor_type="membership"
    )
    mock_uow.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_many_resolves_catalog_and_custom_other_goals(
    service: GoalService, mock_uow: MagicMock
) -> None:
    created = await service.create_many(
        PRINCIPAL,
        client_id=CLIENT_ID,
        items=[
            (GoalDuration.SHORT_TERM, "emergency_fund", None),
            (GoalDuration.MEDIUM_TERM, "other", "  Save for sabbatical  "),
        ],
    )

    assert len(created) == 2
    assert created[1].goal_type is None
    assert created[1].name == "Save for sabbatical"
    assert created[1].category == "Other"
    assert created[1].status == GoalStatus.ACTIVE
    mock_uow.goals.list_goal_types.assert_awaited_once()
    mock_uow.goals.add_many.assert_awaited_once_with(created)
    mock_uow.commit.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("duration", "goal_type", "name", "match"),
    [
        (GoalDuration.SHORT_TERM, "invalid_goal", None, "Invalid goal type"),
        (GoalDuration.SHORT_TERM, "retirement", None, "Invalid goal type"),
        (GoalDuration.LONG_TERM, "other", "   ", "description is required"),
    ],
)
async def test_create_many_rejects_invalid_goals_without_committing(
    service: GoalService,
    mock_uow: MagicMock,
    duration: GoalDuration,
    goal_type: str,
    name: str | None,
    match: str,
) -> None:
    with pytest.raises(ValidationDomainError, match=match):
        await service.create_many(
            PRINCIPAL,
            client_id=CLIENT_ID,
            items=[(duration, goal_type, name)],
        )

    mock_uow.goals.add_many.assert_not_awaited()
    mock_uow.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_goal_soft_deletes_and_commits(
    service: GoalService, mock_uow: MagicMock
) -> None:
    goal = _make_goal()
    mock_uow.goals.get_by_id.return_value = goal

    await service.delete_goal(PRINCIPAL, client_id=CLIENT_ID, goal_id=GOAL_ID, now=NOW)

    assert goal.status == GoalStatus.DELETED
    assert goal.deleted_at == NOW
    mock_uow.goals.save.assert_awaited_once_with(goal)
    mock_uow.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_delete_missing_goal_or_inaccessible_client_raises_not_found(
    service: GoalService, mock_uow: MagicMock
) -> None:
    mock_uow.goals.get_by_id.return_value = None
    with pytest.raises(GoalNotFoundError):
        await service.delete_goal(
            PRINCIPAL, client_id=CLIENT_ID, goal_id=GOAL_ID, now=NOW
        )

    mock_uow.clients.get_by_id.return_value = _make_client(advisor_id=OTHER_MEM_ID)
    with pytest.raises(ClientNotFoundError):
        await service.list_for_client(PRINCIPAL, client_id=CLIENT_ID)

    mock_uow.goals.save.assert_not_awaited()
    mock_uow.commit.assert_not_awaited()
