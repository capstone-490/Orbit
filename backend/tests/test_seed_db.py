# 50% or more AI-generated code
from __future__ import annotations

from contextlib import ExitStack
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid7

import pytest

from app.dependencies.authentication import AuthPrincipal
from app.domain.defaults import DEFAULT_MEETING_TYPES
from app.domain.exceptions import DuplicateEmailError
from scripts import seed_db_v2


def _make_session_record(email: str) -> SimpleNamespace:
    return SimpleNamespace(
        identity_id=uuid7(),
        organization_id=uuid7(),
        subscription_id=uuid7(),
        membership_id=uuid7(),
        email=email,
    )


def _make_principal(email: str = "advisor@orbit.local") -> AuthPrincipal:
    return AuthPrincipal(
        identity_id=uuid7(),
        organization_id=uuid7(),
        subscription_id=uuid7(),
        membership_id=uuid7(),
        email=email,
    )


def test_seed_specs_define_isolated_orgs_and_unique_defaults() -> None:
    advisors = seed_db_v2.SEED_ADVISORS
    assert len(advisors) >= 2
    assert len({a.organization_name for a in advisors}) == len(advisors)
    assert len({a.email.lower() for a in advisors}) == len(advisors)
    assert len({a.token_prefix for a in advisors}) == len(advisors)

    slugs = [str(mt["slug"]) for mt in DEFAULT_MEETING_TYPES]
    assert len(slugs) == 6
    assert len(set(slugs)) == 6


@pytest.mark.asyncio
async def test_seed_skips_in_production_by_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("SEED_DB_ALLOW_PROD", raising=False)

    with patch("scripts.seed_db_v2.build_async_engine") as build_engine:
        await seed_db_v2.seed()

    build_engine.assert_not_called()


@pytest.mark.asyncio
async def test_seed_provisions_orgs_handles_duplicates_and_disposes_engine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ENVIRONMENT", "development")

    engine = MagicMock()
    engine.dispose = AsyncMock()

    ff_service = MagicMock()
    ff_service.seed_from_config = AsyncMock(return_value=2)

    first_rec = _make_session_record(seed_db_v2.SEED_ADVISORS[0].email)
    second_rec = _make_session_record(seed_db_v2.SEED_ADVISORS[1].email)

    auth_service = MagicMock()
    auth_service.register_advisor = AsyncMock(
        side_effect=[first_rec, DuplicateEmailError("already exists")]
    )
    auth_service.issue_session_for_verified_email = AsyncMock(
        return_value=SimpleNamespace(session=second_rec)
    )

    with (
        patch("scripts.seed_db_v2.build_async_engine", return_value=engine),
        patch("scripts.seed_db_v2.build_session_factory", return_value=MagicMock()),
        patch("scripts.seed_db_v2.FeatureFlagService", return_value=ff_service),
        patch("scripts.seed_db_v2.AuthService", return_value=auth_service),
        patch(
            "scripts.seed_db_v2._ensure_advisor_schedule_defaults",
            new=AsyncMock(return_value={}),
        ) as ensure_defaults,
        patch(
            "scripts.seed_db_v2._seed_advisor_workspace",
            new=AsyncMock(return_value=[str(uuid7())]),
        ) as seed_workspace,
    ):
        await seed_db_v2.seed()

    ff_service.seed_from_config.assert_awaited_once()
    assert auth_service.register_advisor.await_count == len(seed_db_v2.SEED_ADVISORS)
    auth_service.issue_session_for_verified_email.assert_awaited_once_with(
        seed_db_v2.SEED_ADVISORS[1].email
    )
    ensure_defaults.assert_awaited_once()
    assert seed_workspace.await_count == len(seed_db_v2.SEED_ADVISORS)
    engine.dispose.assert_awaited_once()


@pytest.mark.asyncio
async def test_seed_disposes_engine_when_seeding_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ENVIRONMENT", "development")

    engine = MagicMock()
    engine.dispose = AsyncMock()

    ff_service = MagicMock()
    ff_service.seed_from_config = AsyncMock(side_effect=RuntimeError("db error"))

    with (
        patch("scripts.seed_db_v2.build_async_engine", return_value=engine),
        patch("scripts.seed_db_v2.build_session_factory", return_value=MagicMock()),
        patch("scripts.seed_db_v2.FeatureFlagService", return_value=ff_service),
        pytest.raises(RuntimeError, match="db error"),
    ):
        await seed_db_v2.seed()

    engine.dispose.assert_awaited_once()


@pytest.mark.asyncio
async def test_seed_advisor_workspace_is_idempotent_when_clients_exist() -> None:
    existing_id = uuid7()
    client_service = MagicMock()
    client_service.list_clients = AsyncMock(
        return_value=[SimpleNamespace(id=existing_id)]
    )
    client_service.create_client = AsyncMock()

    with patch("scripts.seed_db_v2.ClientService", return_value=client_service):
        ids = await seed_db_v2._seed_advisor_workspace(
            MagicMock(),
            principal=_make_principal(),
            spec=seed_db_v2.SEED_ADVISORS[0],
            now=datetime(2026, 11, 29, 12, 0, tzinfo=UTC),
        )

    assert ids == [str(existing_id)]
    client_service.create_client.assert_not_awaited()


@pytest.mark.asyncio
async def test_seed_advisor_workspace_creates_starter_records_when_empty() -> None:
    c1, c2 = SimpleNamespace(id=uuid7()), SimpleNamespace(id=uuid7())
    client_service = MagicMock()
    client_service.list_clients = AsyncMock(return_value=[])
    client_service.create_client = AsyncMock(side_effect=[c1, c2])

    with ExitStack() as stack:
        stack.enter_context(
            patch("scripts.seed_db_v2.ClientService", return_value=client_service)
        )
        for optional_service in ("NoteService", "TaskService", "MeetingService"):
            if hasattr(seed_db_v2, optional_service):
                svc = MagicMock()
                svc.create_note = AsyncMock()
                svc.create_task = AsyncMock()
                svc.create_meeting = AsyncMock()
                stack.enter_context(
                    patch(f"scripts.seed_db_v2.{optional_service}", return_value=svc)
                )

        ids = await seed_db_v2._seed_advisor_workspace(
            MagicMock(),
            principal=_make_principal(),
            spec=seed_db_v2.SEED_ADVISORS[0],
            now=datetime(2026, 11, 29, 12, 0, tzinfo=UTC),
        )

    assert ids == [str(c1.id), str(c2.id)]
    assert client_service.create_client.await_count == 2


@pytest.mark.asyncio
async def test_ensure_advisor_schedule_defaults_delegates_to_schedule_repo() -> None:
    advisor_row = {
        "organization_id": uuid7(),
        "subscription_id": uuid7(),
        "membership_id": uuid7(),
        "email": "advisor@orbit.local",
        "display_name": "Alex Tremblay",
        "timezone": "America/Toronto",
    }
    now = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)
    expected_tokens = [f"demo-{mt['slug']}" for mt in DEFAULT_MEETING_TYPES]

    async def _fake_execute(stmt: Any, *args: Any, **kwargs: Any) -> MagicMock:
        res = MagicMock()
        if "FROM memberships" in str(stmt):
            res.mappings.return_value.all.return_value = [advisor_row]
        return res

    begin_ctx = MagicMock()
    begin_ctx.__aenter__ = AsyncMock(return_value=None)
    begin_ctx.__aexit__ = AsyncMock(return_value=None)

    session = MagicMock()
    session.execute = AsyncMock(side_effect=_fake_execute)
    session.begin = MagicMock(return_value=begin_ctx)

    session_ctx = MagicMock()
    session_ctx.__aenter__ = AsyncMock(return_value=session)
    session_ctx.__aexit__ = AsyncMock(return_value=None)
    session_factory = MagicMock(return_value=session_ctx)

    tenant_uow = MagicMock()
    tenant_uow.__aenter__ = AsyncMock(return_value=tenant_uow)
    tenant_uow.__aexit__ = AsyncMock(return_value=None)
    tenant_uow.set_tenant_context = AsyncMock()
    tenant_uow.commit = AsyncMock()
    tenant_uow.schedules = MagicMock(
        ensure_advisor_defaults=AsyncMock(return_value=expected_tokens)
    )

    with patch("scripts.seed_db_v2.SqlAlchemyUnitOfWork", return_value=tenant_uow):
        tokens = await seed_db_v2._ensure_advisor_schedule_defaults(
            session_factory,
            token_prefix_by_email={"advisor@orbit.local": "demo"},
            now=now,
        )

    assert tokens == {"advisor@orbit.local": expected_tokens}
    tenant_uow.set_tenant_context.assert_awaited_once_with(
        advisor_row["organization_id"],
        actor_id=advisor_row["membership_id"],
        actor_type="membership",
    )
    tenant_uow.schedules.ensure_advisor_defaults.assert_awaited_once_with(
        organization_id=advisor_row["organization_id"],
        subscription_id=advisor_row["subscription_id"],
        advisor_membership_id=advisor_row["membership_id"],
        display_name=advisor_row["display_name"],
        timezone=advisor_row["timezone"],
        now=now,
        token_prefix="demo",
    )
    tenant_uow.commit.assert_awaited_once()
