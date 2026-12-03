from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import pytest
from sqlalchemy.exc import DBAPIError

import app.infrastructure.repositories.client as repository_module
from app.domain.entities import Client
from app.domain.enums import ClientStatus, OnboardingStage
from app.domain.exceptions import DuplicateClientEmailError
from app.infrastructure.repositories.client import SqlAlchemyClientRepository

ORG_ID = UUID("11111111-1111-4111-8111-111111111111")
SUB_ID = UUID("22222222-2222-4222-8222-222222222222")
CLIENT_ID = UUID("33333333-3333-4333-8333-333333333333")
ADVISOR_ID = UUID("44444444-4444-4444-8444-444444444444")
NOW = datetime(2026, 11, 22, 12, 0, tzinfo=UTC)


def make_client(**overrides: Any) -> Client:
    defaults: dict[str, Any] = {
        "id": CLIENT_ID,
        "organization_id": ORG_ID,
        "subscription_id": SUB_ID,
        "display_name": "John Doe",
        "email": "john@example.com",
        "phone": "1234567890",
        "address": "123 Main Street",
        "date_of_birth": date(1990, 1, 1),
        "occupation": "Engineer",
        "onboarding_stage": None,
        "primary_advisor_membership_id": ADVISOR_ID,
        "last_contacted_at": None,
        "status": ClientStatus.ACTIVE,
    }
    defaults.update(overrides)
    return Client(**defaults)


def make_row(**overrides: Any) -> dict[str, Any]:
    defaults: dict[str, Any] = {
        "id": CLIENT_ID,
        "organization_id": ORG_ID,
        "subscription_id": SUB_ID,
        "display_name": "John Doe",
        "email": "john@example.com",
        "phone": "1234567890",
        "address": "123 Main Street",
        "date_of_birth": date(1990, 1, 1),
        "occupation": "Engineer",
        "onboarding_stage": None,
        "primary_advisor_membership_id": ADVISOR_ID,
        "last_contacted_at": NOW,
        "status": ClientStatus.ACTIVE.value,
        "created_at": NOW,
        "updated_at": NOW,
        "deleted_at": None,
    }
    defaults.update(overrides)
    return defaults


def mock_execute_result(session: MagicMock, *, first=None, all_rows=None, one=None):
    mappings = MagicMock()
    mappings.first.return_value = first
    mappings.all.return_value = all_rows or []
    mappings.one.return_value = one
    result = MagicMock()
    result.mappings.return_value = mappings
    session.execute.return_value = result


@pytest.fixture
def mock_session() -> MagicMock:
    session = MagicMock()
    session.execute = AsyncMock()
    return session


@pytest.fixture
def repo(mock_session: MagicMock) -> SqlAlchemyClientRepository:
    return SqlAlchemyClientRepository(mock_session)


@pytest.mark.asyncio
@pytest.mark.parametrize("for_update", [False, True])
async def test_get_by_id_returns_client_and_applies_lock_option(
    repo: SqlAlchemyClientRepository,
    mock_session: MagicMock,
    for_update: bool,
):
    mock_execute_result(mock_session, first=make_row())

    result = await repo.get_by_id(
        ORG_ID,
        SUB_ID,
        CLIENT_ID,
        advisor_membership_id=ADVISOR_ID,
        for_update=for_update,
    )

    assert isinstance(result, Client)
    assert result.id == CLIENT_ID
    assert result.last_contacted_at == NOW
    stmt = str(mock_session.execute.await_args.args[0])
    assert ("FOR UPDATE" in stmt) is for_update


@pytest.mark.asyncio
async def test_list_by_subscription_returns_mapped_clients(
    repo: SqlAlchemyClientRepository,
    mock_session: MagicMock,
):
    mock_execute_result(
        mock_session, all_rows=[make_row(), make_row(display_name="Jane")]
    )

    results = await repo.list_by_subscription(
        ORG_ID, SUB_ID, advisor_membership_id=ADVISOR_ID, limit=20, offset=5
    )

    assert [c.display_name for c in results] == ["John Doe", "Jane"]


@pytest.mark.asyncio
async def test_add_and_save_populate_timestamps(
    repo: SqlAlchemyClientRepository,
    mock_session: MagicMock,
):
    client = make_client(onboarding_stage=OnboardingStage.FINANCIAL_PLAN)
    mock_execute_result(mock_session, one={"created_at": NOW, "updated_at": NOW})

    await repo.add(client)
    assert client.created_at == NOW
    assert client.updated_at == NOW

    later = datetime(2026, 11, 23, 12, 0, tzinfo=UTC)
    mock_execute_result(mock_session, first={"updated_at": later})

    await repo.save(client)
    assert client.updated_at == later


def test_row_to_entity_handles_nullable_fields_and_enums(
    repo: SqlAlchemyClientRepository,
):
    stage = OnboardingStage.TAX_EDUCATION
    row = make_row(
        email=None,
        phone=None,
        address=None,
        date_of_birth=None,
        occupation=None,
        onboarding_stage=stage.value,
        primary_advisor_membership_id=None,
        last_contacted_at=None,
        status=ClientStatus.INACTIVE.value,
    )

    client = repo._row_to_entity(row)

    assert client.onboarding_stage == stage
    assert client.status == ClientStatus.INACTIVE
    assert client.email is None
    assert client.last_contacted_at is None
    assert client.primary_advisor_membership_id is None


@pytest.mark.asyncio
async def test_save_keeps_existing_timestamp_when_no_row_updated(
    repo: SqlAlchemyClientRepository,
    mock_session: MagicMock,
):
    client = make_client(updated_at=NOW)
    mock_execute_result(mock_session, first=None)

    await repo.save(client)

    assert client.updated_at == NOW


@pytest.mark.asyncio
async def test_get_by_id_returns_none_when_not_found(
    repo: SqlAlchemyClientRepository,
    mock_session: MagicMock,
):
    mock_execute_result(mock_session, first=None)

    assert await repo.get_by_id(ORG_ID, SUB_ID, CLIENT_ID) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("method_name", ["add", "save"])
@pytest.mark.parametrize("is_duplicate_email", [True, False])
async def test_write_translates_duplicate_email_and_reraises_other_errors(
    repo: SqlAlchemyClientRepository,
    mock_session: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    method_name: str,
    is_duplicate_email: bool,
):
    err = DBAPIError("SQL", {}, Exception("db error"))
    mock_session.execute.side_effect = err
    monkeypatch.setattr(
        repository_module,
        "_is_unique_violation",
        lambda exc, constraint: (
            is_duplicate_email and constraint == "uq_clients_subscription_email"
        ),
    )

    expected_exc = DuplicateClientEmailError if is_duplicate_email else DBAPIError
    with pytest.raises(expected_exc):
        await getattr(repo, method_name)(make_client())
