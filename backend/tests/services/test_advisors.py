# 50% or more AI-generated code
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid7

import pytest

from app.dependencies.authentication import AuthPrincipal
from app.domain.entities import AdvisorProfile
from app.domain.exceptions import AdvisorProfileNotFoundError
from app.domain.structs import AdvisorBookingLinkSummary
from app.services.advisors import AdvisorService

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)


def _make_principal() -> AuthPrincipal:
    return AuthPrincipal(
        identity_id=uuid7(),
        organization_id=uuid7(),
        subscription_id=uuid7(),
        membership_id=uuid7(),
        email="advisor@orbit.local",
    )


def _make_profile(principal: AuthPrincipal, **overrides: Any) -> AdvisorProfile:
    data: dict[str, Any] = {
        "id": uuid7(),
        "organization_id": principal.organization_id,
        "membership_id": principal.membership_id,
        "display_name": "Alex Tremblay",
        "license_number": "LIC-100",
        "jurisdictions": ("ON", "QC"),
        "supervisory_membership_id": None,
        "timezone": "America/Toronto",
        "booking_enabled": True,
        "created_at": NOW,
        "updated_at": NOW,
    }
    data.update(overrides)
    return AdvisorProfile(**data)


@pytest.fixture
def uow() -> MagicMock:
    mock = MagicMock()
    mock.__aenter__ = AsyncMock(return_value=mock)
    mock.__aexit__ = AsyncMock(return_value=None)
    mock.set_tenant_context = AsyncMock()
    mock.commit = AsyncMock()
    mock.advisors = MagicMock()
    mock.advisors.get_by_membership_id = AsyncMock()
    mock.advisors.list_active_booking_links = AsyncMock()
    mock.advisors.save = AsyncMock()
    return mock


@pytest.fixture
def service(uow: MagicMock) -> AdvisorService:
    return AdvisorService(uow)


@pytest.mark.asyncio
async def test_get_my_profile_returns_profile_and_sets_tenant_context(
    service: AdvisorService, uow: MagicMock
) -> None:
    principal = _make_principal()
    expected = _make_profile(principal)
    uow.advisors.get_by_membership_id.return_value = expected

    profile = await service.get_my_profile(principal)

    assert profile is expected
    uow.set_tenant_context.assert_awaited_once_with(
        principal.organization_id,
        actor_id=principal.actor_id,
        actor_type=principal.actor_type,
    )
    uow.advisors.get_by_membership_id.assert_awaited_once_with(
        principal.organization_id, principal.membership_id
    )


@pytest.mark.asyncio
async def test_get_my_profile_raises_when_missing(
    service: AdvisorService, uow: MagicMock
) -> None:
    uow.advisors.get_by_membership_id.return_value = None

    with pytest.raises(AdvisorProfileNotFoundError):
        await service.get_my_profile(_make_principal())


@pytest.mark.asyncio
async def test_list_my_booking_links_delegates_with_tenant_scope(
    service: AdvisorService, uow: MagicMock
) -> None:
    principal = _make_principal()
    link = AdvisorBookingLinkSummary(
        id=uuid7(),
        public_token="demo-intro",
        title="Intro — Alex Tremblay",
        meeting_type_slug="corporate_introduction",
        meeting_type_title="Corporate Introduction",
        duration_minutes=30,
        expires_at=NOW + timedelta(days=365),
    )
    uow.advisors.list_active_booking_links.return_value = [link]

    links = await service.list_my_booking_links(principal, now=NOW)

    assert links == [link]
    uow.advisors.list_active_booking_links.assert_awaited_once_with(
        principal.organization_id,
        principal.subscription_id,
        principal.membership_id,
        now=NOW,
    )


@pytest.mark.asyncio
async def test_update_my_profile_trims_fields_and_commits(
    service: AdvisorService, uow: MagicMock
) -> None:
    principal = _make_principal()
    profile = _make_profile(principal)
    uow.advisors.get_by_membership_id.return_value = profile

    updated = await service.update_my_profile(
        principal,
        display_name="  Jordan Patel  ",
        license_number="  LIC-200  ",
        jurisdictions=[" BC ", "", "  AB"],
        timezone="America/Vancouver",
        booking_enabled=False,
    )

    assert updated.display_name == "Jordan Patel"
    assert updated.license_number == "LIC-200"
    assert updated.jurisdictions == ("BC", "AB")
    assert updated.timezone == "America/Vancouver"
    assert updated.booking_enabled is False
    uow.advisors.get_by_membership_id.assert_awaited_once_with(
        principal.organization_id, principal.membership_id, for_update=True
    )
    uow.advisors.save.assert_awaited_once_with(profile)
    uow.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_update_my_profile_clears_optional_fields_and_preserves_unset(
    service: AdvisorService, uow: MagicMock
) -> None:
    principal = _make_principal()
    profile = _make_profile(principal)
    uow.advisors.get_by_membership_id.return_value = profile

    updated = await service.update_my_profile(
        principal,
        license_number="",
        jurisdictions=None,
    )

    assert updated.display_name == "Alex Tremblay"
    assert updated.license_number is None
    assert updated.jurisdictions == ()
    assert updated.timezone == "America/Toronto"
    assert updated.booking_enabled is True
    uow.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_update_my_profile_raises_when_missing(
    service: AdvisorService, uow: MagicMock
) -> None:
    uow.advisors.get_by_membership_id.return_value = None

    with pytest.raises(AdvisorProfileNotFoundError):
        await service.update_my_profile(_make_principal(), display_name="New Name")

    uow.advisors.save.assert_not_awaited()
    uow.commit.assert_not_awaited()
