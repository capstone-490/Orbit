from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID

import pytest

import app.auth as auth_core
import app.services.auth as auth_module
from app.dependencies.authentication import AuthPrincipal, decode_access_token
from app.domain.entities import AdvisorSessionRecord
from app.domain.exceptions import (
    AuthenticationError,
    DuplicateEmailError,
    InvalidCredentialsError,
    InvalidResetTokenError,
)
from app.services.auth import RESET_TOKEN_TTL_MINUTES, AuthService, _hash_reset_token

IDENTITY_ID = UUID("11111111-1111-4111-8111-111111111111")
ORG_ID = UUID("22222222-2222-4222-8222-222222222222")
SUB_ID = UUID("33333333-3333-4333-8333-333333333333")
MEM_ID = UUID("44444444-4444-4444-8444-444444444444")
PROFILE_ID = UUID("55555555-5555-4555-8555-555555555555")
NOW = datetime(2026, 11, 25, 16, 0, tzinfo=UTC)

PRINCIPAL = AuthPrincipal(
    identity_id=IDENTITY_ID,
    organization_id=ORG_ID,
    subscription_id=SUB_ID,
    membership_id=MEM_ID,
    email="advisor@example.com",
)


def make_session(**overrides: Any) -> AdvisorSessionRecord:
    defaults: dict[str, Any] = {
        "identity_id": IDENTITY_ID,
        "organization_id": ORG_ID,
        "subscription_id": SUB_ID,
        "membership_id": MEM_ID,
        "advisor_profile_id": PROFILE_ID,
        "email": "advisor@example.com",
        "display_name": "Alice Advisor",
        "timezone": "America/Toronto",
        "password_hash": "hashed::CorrectPassword123!",
    }
    defaults.update(overrides)
    return AdvisorSessionRecord(**defaults)


@pytest.fixture(autouse=True)
def fast_crypto_and_settings(monkeypatch: pytest.MonkeyPatch):
    """Avoids 600k PBKDF2 iterations in unit tests and pins JWT/frontend config."""
    monkeypatch.setattr(
        auth_core.settings, "ORBIT_AUTH_SECRET", "unit-test-secret-at-least-32-bytes!!"
    )
    monkeypatch.setattr(auth_module.settings, "FRONTEND_URL", "https://orbit.test")
    monkeypatch.setattr(
        auth_module,
        "hash_password_async",
        AsyncMock(side_effect=lambda pw: f"hashed::{pw}"),
    )
    monkeypatch.setattr(
        auth_module,
        "verify_password_async",
        AsyncMock(side_effect=lambda pw, stored: stored == f"hashed::{pw}"),
    )


@pytest.fixture
def mock_uow() -> MagicMock:
    uow = MagicMock()
    uow.__aenter__ = AsyncMock(return_value=uow)
    uow.__aexit__ = AsyncMock(return_value=None)
    uow.set_tenant_context = AsyncMock()
    uow.commit = AsyncMock()
    uow.identities = MagicMock(
        provision_local_advisor=AsyncMock(
            return_value=make_session(password_hash=None)
        ),
        get_local_advisor_by_email=AsyncMock(return_value=None),
        get_advisor_session_by_membership=AsyncMock(return_value=None),
        replace_password_reset_token=AsyncMock(),
        is_reset_token_valid=AsyncMock(return_value=True),
        consume_reset_token_and_update_password=AsyncMock(return_value=IDENTITY_ID),
    )
    uow.schedules = MagicMock(ensure_advisor_defaults=AsyncMock(return_value=[]))
    uow.outbox = MagicMock(enqueue_tuple_upserts=AsyncMock())
    return uow


@pytest.fixture
def service(mock_uow: MagicMock) -> AuthService:
    return AuthService(mock_uow)


# --- Basic Cases ---


@pytest.mark.asyncio
async def test_register_advisor_provisions_tenant_and_enqueues_structural_tuples(
    service: AuthService,
    mock_uow: MagicMock,
):
    record = await service.register_advisor(
        display_name="  Alice Advisor  ",
        email="advisor@example.com",
        password="SuperSecurePassword123!",
    )

    assert record.email == "advisor@example.com"
    provision_kwargs = mock_uow.identities.provision_local_advisor.await_args.kwargs
    assert provision_kwargs["organization_name"] == "Alice Advisor's Practice"
    assert provision_kwargs["password_hash"] == "hashed::SuperSecurePassword123!"

    enqueued = mock_uow.outbox.enqueue_tuple_upserts.await_args.kwargs["tuples"]
    assert len(enqueued) == 4
    assert {t.relation for t in enqueued} == {"owner", "organization", "member_self"}
    mock_uow.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_login_issues_decodable_jwt_and_get_me_enforces_tenant_context(
    service: AuthService,
    mock_uow: MagicMock,
):
    session = make_session()
    mock_uow.identities.get_local_advisor_by_email.return_value = session
    mock_uow.identities.get_advisor_session_by_membership.return_value = session

    login_result = await service.login(
        email="advisor@example.com", password="CorrectPassword123!"
    )
    assert decode_access_token(login_result.access_token) == PRINCIPAL
    assert login_result.session is session

    me = await service.get_me(PRINCIPAL)
    assert me is session
    # get_me must run under tenant RLS (no bypass_rls)
    mock_uow.set_tenant_context.assert_awaited_with(
        ORG_ID, actor_id=MEM_ID, actor_type="membership"
    )


@pytest.mark.asyncio
async def test_password_reset_flow_hashes_token_sends_email_and_consumes_token(
    service: AuthService,
    mock_uow: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
):
    mock_uow.identities.get_local_advisor_by_email.return_value = make_session()
    monkeypatch.setattr(
        auth_module.secrets, "token_urlsafe", lambda _n: "raw-reset-token-1234567890"
    )
    sent_emails: list[dict] = []
    monkeypatch.setattr(
        auth_module, "send_email", lambda **kwargs: sent_emails.append(kwargs)
    )

    await service.forgot_password(email="advisor@example.com", now=NOW)

    expected_hash = _hash_reset_token("raw-reset-token-1234567890")
    mock_uow.identities.replace_password_reset_token.assert_awaited_once_with(
        identity_id=IDENTITY_ID,
        token_hash=expected_hash,
        expires_at=NOW + timedelta(minutes=RESET_TOKEN_TTL_MINUTES),
    )
    assert len(sent_emails) == 1
    assert sent_emails[0]["to"] == "advisor@example.com"
    assert (
        "https://orbit.test/reset-password?token=raw-reset-token-1234567890"
        in sent_emails[0]["body"]
    )

    await service.validate_reset_token(raw_token="raw-reset-token-1234567890", now=NOW)
    await service.reset_password(
        raw_token="raw-reset-token-1234567890",
        new_password="BrandNewPassword123!",
        now=NOW,
    )
    mock_uow.identities.consume_reset_token_and_update_password.assert_awaited_once_with(
        token_hash=expected_hash,
        new_password_hash="hashed::BrandNewPassword123!",
        now=NOW,
    )
    assert mock_uow.commit.await_count == 2


# --- Edge Cases ---


@pytest.mark.asyncio
async def test_forgot_password_for_unknown_email_silently_noops(
    service: AuthService,
    mock_uow: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
):
    mock_send = MagicMock()
    monkeypatch.setattr(auth_module, "send_email", mock_send)
    mock_uow.identities.get_local_advisor_by_email.return_value = None

    await service.forgot_password(email="nobody@example.com", now=NOW)

    mock_uow.identities.replace_password_reset_token.assert_not_awaited()
    mock_uow.commit.assert_not_awaited()
    mock_send.assert_not_called()


@pytest.mark.asyncio
async def test_login_unknown_email_runs_dummy_password_check_to_avoid_timing_leak(
    service: AuthService,
    mock_uow: MagicMock,
):
    mock_uow.identities.get_local_advisor_by_email.return_value = None

    with patch.object(
        auth_module,
        "verify_password_async",
        new_callable=AsyncMock,
    ) as mock_verify_password:
        with pytest.raises(InvalidCredentialsError):
            await service.login(
                email="missing@example.com",
                password="AnyPassword123!",
            )

        mock_verify_password.assert_awaited_once_with(
            "AnyPassword123!",
            auth_module.DUMMY_PASSWORD_HASH,
        )


# --- Failure Cases ---


@pytest.mark.asyncio
async def test_register_duplicate_email_propagates_without_outbox_or_commit(
    service: AuthService,
    mock_uow: MagicMock,
):
    mock_uow.identities.provision_local_advisor.side_effect = DuplicateEmailError(
        "duplicate"
    )

    with pytest.raises(DuplicateEmailError):
        await service.register_advisor(
            display_name="Dup",
            email="dup@example.com",
            password="SuperSecurePassword123!",
        )

    mock_uow.outbox.enqueue_tuple_upserts.assert_not_awaited()
    mock_uow.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_login_wrong_password_and_inactive_session_raise_auth_errors(
    service: AuthService,
    mock_uow: MagicMock,
):
    mock_uow.identities.get_local_advisor_by_email.return_value = make_session()
    with pytest.raises(InvalidCredentialsError):
        await service.login(email="advisor@example.com", password="WrongPassword123!")

    mock_uow.identities.get_advisor_session_by_membership.return_value = None
    with pytest.raises(AuthenticationError):
        await service.get_me(PRINCIPAL)


@pytest.mark.asyncio
async def test_invalid_or_expired_reset_token_raises_without_committing(
    service: AuthService,
    mock_uow: MagicMock,
):
    mock_uow.identities.is_reset_token_valid.return_value = False
    with pytest.raises(InvalidResetTokenError):
        await service.validate_reset_token(raw_token="bad-token-1234567890", now=NOW)

    mock_uow.identities.consume_reset_token_and_update_password.return_value = None
    with pytest.raises(InvalidResetTokenError):
        await service.reset_password(
            raw_token="bad-token-1234567890",
            new_password="BrandNewPassword123!",
            now=NOW,
        )

    mock_uow.commit.assert_not_awaited()
