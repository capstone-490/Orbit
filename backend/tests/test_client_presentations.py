from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v2.routers import client_presentations as presentation_router
from app.dependencies.authentication import AuthPrincipal, get_current_principal
from app.dependencies.uow import get_client_presentation_service
from app.domain.entities import ClientPresentation
from app.domain.exceptions import ClientNotFoundError, ResourceNotFoundError
from app.services.client_presentations import ClientPresentationService

ORG_ID = UUID("11111111-1111-4111-8111-111111111111")
SUB_ID = UUID("22222222-2222-4222-8222-222222222222")
CLIENT_ID = UUID("33333333-3333-4333-8333-333333333333")
MEMBERSHIP_ID = UUID("44444444-4444-4444-8444-444444444444")
PRINCIPAL = AuthPrincipal(
    identity_id=UUID("66666666-6666-4666-8666-666666666666"),
    organization_id=ORG_ID,
    subscription_id=SUB_ID,
    membership_id=MEMBERSHIP_ID,
    email="advisor@example.com",
)


def make_presentation(**overrides):
    values = {
        "slug": "fc2-tax",
        "name": "FC2 Tax",
        "stage": "Tax Education",
        "deck_url": None,
        "status": "in_progress",
        "completed_at": None,
        "updated_at": None,
    }
    values.update(overrides)
    return ClientPresentation(**values)


def make_test_client(service):
    app = FastAPI()
    app.include_router(presentation_router.router)
    app.dependency_overrides[get_current_principal] = lambda: PRINCIPAL
    app.dependency_overrides[get_client_presentation_service] = lambda: service
    return TestClient(app)


def make_uow(client):
    uow = MagicMock()
    uow.__aenter__ = AsyncMock(return_value=uow)
    uow.__aexit__ = AsyncMock(return_value=None)
    uow.set_tenant_context = AsyncMock()
    uow.clients.get_by_id = AsyncMock(return_value=client)
    uow.client_presentations.list_for_client = AsyncMock(return_value=[])
    uow.client_presentations.set_status = AsyncMock(return_value=make_presentation())
    uow.commit = AsyncMock()
    return uow


def test_list_presentations_returns_shared_catalog_and_client_status():
    service = MagicMock()
    service.list_for_client = AsyncMock(return_value=[make_presentation()])
    response = make_test_client(service).get(f"/clients/{CLIENT_ID}/presentations")

    assert response.status_code == 200
    assert response.json() == [
        {
            "slug": "fc2-tax",
            "name": "FC2 Tax",
            "stage": "Tax Education",
            "deck_url": None,
            "status": "in_progress",
            "completed_at": None,
            "updated_at": None,
        }
    ]
    service.list_for_client.assert_awaited_once_with(PRINCIPAL, client_id=CLIENT_ID)


def test_update_status_accepts_completed_timestamp():
    completed_at = datetime(2026, 12, 5, 1, tzinfo=UTC)
    service = MagicMock()
    service.update_status = AsyncMock(
        return_value=make_presentation(status="completed", completed_at=completed_at)
    )

    response = make_test_client(service).put(
        f"/clients/{CLIENT_ID}/presentations/fc2-tax",
        json={"status": "completed"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "status": "completed",
        "completed_at": "2026-12-05T01:00:00Z",
        "updated_at": None,
    }
    service.update_status.assert_awaited_once_with(
        PRINCIPAL,
        client_id=CLIENT_ID,
        presentation_slug="fc2-tax",
        status="completed",
    )


def test_update_status_rejects_unknown_status():
    service = MagicMock()
    service.update_status = AsyncMock()

    response = make_test_client(service).put(
        f"/clients/{CLIENT_ID}/presentations/fc2-tax",
        json={"status": "skipped"},
    )

    assert response.status_code == 422
    service.update_status.assert_not_awaited()


@pytest.mark.asyncio
async def test_service_scopes_reads_and_updates_to_owning_advisor():
    client = SimpleNamespace(
        organization_id=ORG_ID,
        primary_advisor_membership_id=MEMBERSHIP_ID,
    )
    uow = make_uow(client)
    service = ClientPresentationService(uow)

    await service.list_for_client(PRINCIPAL, client_id=CLIENT_ID)
    await service.update_status(
        PRINCIPAL,
        client_id=CLIENT_ID,
        presentation_slug="fc2-tax",
        status="completed",
    )

    uow.set_tenant_context.assert_awaited()
    uow.client_presentations.list_for_client.assert_awaited_once_with(
        ORG_ID, SUB_ID, CLIENT_ID
    )
    uow.client_presentations.set_status.assert_awaited_once_with(
        ORG_ID, SUB_ID, CLIENT_ID, "fc2-tax", "completed"
    )
    uow.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_service_hides_clients_outside_current_advisor():
    uow = make_uow(None)
    uow.clients.get_by_id = AsyncMock(return_value=None)
    service = ClientPresentationService(uow)

    with pytest.raises(ClientNotFoundError):
        await service.list_for_client(PRINCIPAL, client_id=CLIENT_ID)

    uow.client_presentations.list_for_client.assert_not_awaited()
    uow.client_presentations.set_status.assert_not_awaited()
    uow.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_service_returns_not_found_for_unknown_presentation():
    client = SimpleNamespace(
        organization_id=ORG_ID,
        primary_advisor_membership_id=MEMBERSHIP_ID,
    )
    uow = make_uow(client)
    uow.client_presentations.set_status = AsyncMock(return_value=None)
    service = ClientPresentationService(uow)

    with pytest.raises(ResourceNotFoundError):
        await service.update_status(
            PRINCIPAL,
            client_id=CLIENT_ID,
            presentation_slug="unknown",
            status="completed",
        )

    uow.commit.assert_not_awaited()
