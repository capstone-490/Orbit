from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import pytest

from app.dependencies.authentication import AuthPrincipal
from app.domain.entities import Client
from app.domain.enums import ClientStatus, OnboardingStage
from app.domain.exceptions import ResourceNotFoundError, ValidationDomainError
from app.services.clients import ClientService

ORG_ID = UUID("11111111-1111-4111-8111-111111111111")
SUB_ID = UUID("22222222-2222-4222-8222-222222222222")
CLIENT_ID = UUID("33333333-3333-4333-8333-333333333333")
MEM_ID = UUID("44444444-4444-4444-8444-444444444444")
OTHER_MEM_ID = UUID("99999999-9999-4999-8999-999999999999")
NOW = datetime(2026, 11, 22, 12, 0, tzinfo=UTC)

PRINCIPAL = AuthPrincipal(
    identity_id=UUID("55555555-5555-4555-8555-555555555555"),
    organization_id=ORG_ID,
    subscription_id=SUB_ID,
    membership_id=MEM_ID,
    email="advisor@example.com",
)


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
        "primary_advisor_membership_id": MEM_ID,
        "last_contacted_at": None,
        "status": ClientStatus.ACTIVE,
    }
    defaults.update(overrides)
    return Client(**defaults)


@pytest.fixture
def mock_uow() -> MagicMock:
    uow = MagicMock()
    uow.__aenter__ = AsyncMock(return_value=uow)
    uow.__aexit__ = AsyncMock(return_value=None)
    uow.set_tenant_context = AsyncMock()
    uow.commit = AsyncMock()
    uow.clients = MagicMock(
        list_by_subscription=AsyncMock(return_value=[]),
        get_by_id=AsyncMock(return_value=None),
        add=AsyncMock(),
        save=AsyncMock(),
    )
    uow.outbox = MagicMock(
        enqueue_tuple_upserts=AsyncMock(),
        enqueue_tuple_revocations=AsyncMock(),
    )
    return uow


@pytest.fixture
def service(mock_uow: MagicMock) -> ClientService:
    return ClientService(mock_uow)


@pytest.mark.asyncio
async def test_list_and_get_client_scope_to_principal(
    service: ClientService,
    mock_uow: MagicMock,
):
    client = make_client()
    mock_uow.clients.list_by_subscription.return_value = [client]
    mock_uow.clients.get_by_id.return_value = client

    listed = await service.list_clients(PRINCIPAL, limit=20, offset=10)
    fetched = await service.get_client(PRINCIPAL, client_id=CLIENT_ID)

    assert listed == [client]
    assert fetched is client
    mock_uow.clients.list_by_subscription.assert_awaited_once_with(
        ORG_ID, SUB_ID, advisor_membership_id=MEM_ID, limit=20, offset=10
    )
    mock_uow.clients.get_by_id.assert_awaited_once_with(ORG_ID, SUB_ID, CLIENT_ID)
    mock_uow.set_tenant_context.assert_awaited_with(
        ORG_ID, actor_id=MEM_ID, actor_type="membership"
    )
    mock_uow.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_client_persists_and_enqueues_authz_tuples(
    service: ClientService,
    mock_uow: MagicMock,
):
    created = await service.create_client(
        PRINCIPAL, display_name="  Jane Doe  ", email="JANE@EXAMPLE.COM"
    )

    assert created.display_name == "Jane Doe"
    assert created.email == "jane@example.com"
    assert created.primary_advisor_membership_id == MEM_ID
    assert created.status == ClientStatus.ACTIVE
    mock_uow.clients.add.assert_awaited_once_with(created)
    mock_uow.outbox.enqueue_tuple_upserts.assert_awaited_once()
    mock_uow.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_update_client_normalizes_and_preserves_unset_fields(
    service: ClientService,
    mock_uow: MagicMock,
):
    client = make_client()
    mock_uow.clients.get_by_id.return_value = client

    updated = await service.update_client(
        PRINCIPAL,
        client_id=CLIENT_ID,
        display_name="  Jane Doe  ",
        email="  JANE@EXAMPLE.COM  ",
        onboarding_stage=OnboardingStage.FINANCIAL_PLAN,
        last_contacted_at=NOW,
        status=ClientStatus.INACTIVE,
    )

    assert updated.display_name == "Jane Doe"
    assert updated.email == "jane@example.com"
    assert updated.phone == "1234567890"  # UNSET stays untouched
    assert updated.onboarding_stage == OnboardingStage.FINANCIAL_PLAN
    assert updated.last_contacted_at == NOW
    assert updated.status == ClientStatus.INACTIVE
    mock_uow.clients.save.assert_awaited_once_with(client)
    mock_uow.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_delete_client_soft_deletes_and_revokes_authz_tuples(
    service: ClientService,
    mock_uow: MagicMock,
):
    client = make_client()
    mock_uow.clients.get_by_id.return_value = client

    deleted = await service.delete_client(PRINCIPAL, client_id=CLIENT_ID, now=NOW)

    assert deleted.status == ClientStatus.DELETED
    assert deleted.deleted_at == NOW
    mock_uow.clients.save.assert_awaited_once_with(client)
    mock_uow.outbox.enqueue_tuple_revocations.assert_awaited_once()
    mock_uow.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_update_client_explicit_none_clears_fields_and_rejects_deleted_status(
    service: ClientService,
    mock_uow: MagicMock,
):
    client = make_client()
    mock_uow.clients.get_by_id.return_value = client

    await service.update_client(
        PRINCIPAL,
        client_id=CLIENT_ID,
        email=None,
        phone=None,
    )
    assert client.email is None
    assert client.phone is None
    assert client.status == ClientStatus.ACTIVE
    mock_uow.clients.save.assert_awaited_once_with(client)

    with pytest.raises(ValidationDomainError, match="DELETE"):
        await service.update_client(
            PRINCIPAL,
            client_id=CLIENT_ID,
            status=ClientStatus.DELETED,
        )
    assert client.status == ClientStatus.ACTIVE
    assert mock_uow.clients.save.await_count == 1
    assert mock_uow.commit.await_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "returned_client",
    [None, make_client(primary_advisor_membership_id=OTHER_MEM_ID)],
    ids=["missing", "other_advisor"],
)
async def test_inaccessible_client_raises_not_found_without_mutating(
    service: ClientService,
    mock_uow: MagicMock,
    returned_client: Client | None,
):
    mock_uow.clients.get_by_id.return_value = returned_client

    with pytest.raises(ResourceNotFoundError):
        await service.get_client(PRINCIPAL, client_id=CLIENT_ID)
    with pytest.raises(ResourceNotFoundError):
        await service.update_client(PRINCIPAL, client_id=CLIENT_ID, display_name="X")
    with pytest.raises(ResourceNotFoundError):
        await service.delete_client(PRINCIPAL, client_id=CLIENT_ID, now=NOW)

    mock_uow.clients.save.assert_not_awaited()
    mock_uow.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_update_client_invalid_data_raises_without_saving(
    service: ClientService,
    mock_uow: MagicMock,
):
    mock_uow.clients.get_by_id.return_value = make_client()
    with pytest.raises(ValidationDomainError, match="display_name"):
        await service.update_client(PRINCIPAL, client_id=CLIENT_ID, display_name="   ")
    mock_uow.clients.save.assert_not_awaited()
    mock_uow.commit.assert_not_awaited()
