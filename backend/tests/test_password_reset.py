"""Tests for the v2 password recovery flow.

Runs against an in-memory Unit of Work stand-in, so no Postgres is required.
Exercises the real v2 router, AuthService, SHA-256 token hashing, and PBKDF2
password hashing.
"""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Self
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.exception_handlers import register_domain_exception_handlers
from app.api.v2.routers import auth as auth_router
from app.core.security.passwords import hash_password, verify_password
from app.dependencies.uow import get_clock, get_uow
from app.domain.entities import AdvisorSessionRecord
from app.services import auth as auth_service_module

OLD_PASSWORD = "OldPassword123!"
NEW_PASSWORD = "BrandNewPass456!"
EMAIL = "advisor@example.com"
BASE_NOW = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)

IDENTITY_ID = UUID("11111111-1111-4111-8111-111111111111")
ORG_ID = UUID("22222222-2222-4222-8222-222222222222")
SUB_ID = UUID("33333333-3333-4333-8333-333333333333")
MEM_ID = UUID("44444444-4444-4444-8444-444444444444")
PROFILE_ID = UUID("55555555-5555-4555-8555-555555555555")


class FakeIdentityRepository:
    """In-memory stand-in for identities + local_credentials + password_reset_tokens."""

    def __init__(self) -> None:
        self.advisor = AdvisorSessionRecord(
            identity_id=IDENTITY_ID,
            organization_id=ORG_ID,
            subscription_id=SUB_ID,
            membership_id=MEM_ID,
            advisor_profile_id=PROFILE_ID,
            email=EMAIL,
            display_name="Advisor One",
            timezone="America/Toronto",
            password_hash=hash_password(OLD_PASSWORD),
        )
        self.tokens: list[dict] = []

    async def get_local_advisor_by_email(
        self, email: str
    ) -> AdvisorSessionRecord | None:
        if email.strip().lower() == self.advisor.email.lower():
            return self.advisor
        return None

    async def replace_password_reset_token(
        self, *, identity_id: UUID, token_hash: str, expires_at: datetime
    ) -> None:
        now = datetime.now(UTC)
        for token in self.tokens:
            if token["identity_id"] == identity_id and token["used_at"] is None:
                token["used_at"] = now
        self.tokens.append(
            {
                "identity_id": identity_id,
                "token_hash": token_hash,
                "expires_at": expires_at,
                "used_at": None,
            }
        )

    async def is_reset_token_valid(self, *, token_hash: str, now: datetime) -> bool:
        return any(
            token["token_hash"] == token_hash
            and token["used_at"] is None
            and token["expires_at"] > now
            for token in self.tokens
        )

    async def consume_reset_token_and_update_password(
        self, *, token_hash: str, new_password_hash: str, now: datetime
    ) -> UUID | None:
        for token in self.tokens:
            if (
                token["token_hash"] == token_hash
                and token["used_at"] is None
                and token["expires_at"] > now
            ):
                token["used_at"] = now
                self.advisor = replace(self.advisor, password_hash=new_password_hash)
                return token["identity_id"]
        return None


class FakeUnitOfWork:
    def __init__(self) -> None:
        self.identities = FakeIdentityRepository()
        self.committed = 0

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        if exc_type is not None:
            await self.rollback()

    async def set_tenant_context(self, *args, **kwargs) -> None:
        return None

    async def commit(self) -> None:
        self.committed += 1

    async def rollback(self) -> None:
        return None


@pytest.fixture
def fake_uow() -> FakeUnitOfWork:
    return FakeUnitOfWork()


@pytest.fixture
def clock() -> dict[str, datetime]:
    return {"now": BASE_NOW}


@pytest.fixture
def sent_emails(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, str]]:
    sent: list[dict[str, str]] = []
    monkeypatch.setattr(
        auth_service_module,
        "send_email",
        lambda to, subject, body: sent.append(
            {"to": to, "subject": subject, "body": body}
        ),
    )
    return sent


@pytest.fixture
def client(
    fake_uow: FakeUnitOfWork,
    clock: dict[str, datetime],
    sent_emails: list[dict[str, str]],
) -> TestClient:
    app = FastAPI()
    register_domain_exception_handlers(app)
    app.include_router(auth_router.router, prefix="/api/v2")
    app.dependency_overrides[get_uow] = lambda: fake_uow
    app.dependency_overrides[get_clock] = lambda: clock["now"]
    return TestClient(app)


def request_reset(
    client: TestClient, sent_emails: list[dict[str, str]], email: str = EMAIL
) -> str | None:
    response = client.post("/api/v2/auth/forgot-password", json={"email": email})
    assert response.status_code == 200
    return sent_emails[-1]["body"] if sent_emails else None


def extract_token(body: str | None) -> str:
    assert body is not None
    match = re.search(r"token=([\w\-]+)", body)
    assert match, "reset link with token not found in email body"
    return match.group(1)


# ---------- forgot-password ----------


def test_forgot_password_sends_reset_link_to_registered_email(client, sent_emails):
    response = client.post("/api/v2/auth/forgot-password", json={"email": EMAIL})

    assert response.status_code == 200
    assert len(sent_emails) == 1
    assert sent_emails[0]["to"] == EMAIL
    assert "/reset-password?token=" in sent_emails[0]["body"]


def test_forgot_password_is_case_insensitive(client, sent_emails):
    response = client.post(
        "/api/v2/auth/forgot-password", json={"email": "Advisor@Example.COM"}
    )

    assert response.status_code == 200
    assert len(sent_emails) == 1


def test_forgot_password_gives_same_response_for_unknown_email(
    client, sent_emails, fake_uow
):
    known = client.post("/api/v2/auth/forgot-password", json={"email": EMAIL})
    unknown = client.post(
        "/api/v2/auth/forgot-password", json={"email": "nobody@example.com"}
    )

    assert unknown.status_code == known.status_code == 200
    assert unknown.json() == known.json()
    assert len(sent_emails) == 1
    assert len(fake_uow.identities.tokens) == 1


@pytest.mark.parametrize(
    "bad_email", ["", "not-an-email", "missing@tld", "@example.com"]
)
def test_forgot_password_rejects_invalid_email(client, sent_emails, bad_email):
    response = client.post("/api/v2/auth/forgot-password", json={"email": bad_email})

    assert response.status_code == 422
    assert sent_emails == []


def test_only_token_hash_is_stored(client, sent_emails, fake_uow):
    token = extract_token(request_reset(client, sent_emails))

    assert len(fake_uow.identities.tokens) == 1
    stored_hash = fake_uow.identities.tokens[0]["token_hash"]
    assert token != stored_hash
    assert token not in stored_hash


def test_new_request_invalidates_previous_link(client, sent_emails):
    first = extract_token(request_reset(client, sent_emails))
    second = extract_token(request_reset(client, sent_emails))

    assert first != second
    assert (
        client.get(
            "/api/v2/auth/reset-password/validate", params={"token": first}
        ).status_code
        == 400
    )
    assert (
        client.get(
            "/api/v2/auth/reset-password/validate", params={"token": second}
        ).status_code
        == 200
    )


# ---------- validate ----------


def test_validate_accepts_fresh_token(client, sent_emails):
    token = extract_token(request_reset(client, sent_emails))

    response = client.get(
        "/api/v2/auth/reset-password/validate", params={"token": token}
    )

    assert response.status_code == 200


def test_validate_rejects_unknown_token(client):
    response = client.get(
        "/api/v2/auth/reset-password/validate", params={"token": "x" * 43}
    )

    assert response.status_code == 400
    assert "invalid or has expired" in response.text.lower()


def test_validate_rejects_expired_token(client, sent_emails, clock):
    token = extract_token(request_reset(client, sent_emails))
    clock["now"] = BASE_NOW + timedelta(minutes=31)

    response = client.get(
        "/api/v2/auth/reset-password/validate", params={"token": token}
    )

    assert response.status_code == 400


# ---------- reset-password ----------


def test_reset_password_updates_password_so_new_one_works(
    client, sent_emails, fake_uow
):
    token = extract_token(request_reset(client, sent_emails))

    response = client.post(
        "/api/v2/auth/reset-password", json={"token": token, "password": NEW_PASSWORD}
    )

    assert response.status_code == 200
    stored_hash = fake_uow.identities.advisor.password_hash
    assert stored_hash is not None
    assert verify_password(NEW_PASSWORD, stored_hash)
    assert not verify_password(OLD_PASSWORD, stored_hash)


def test_reset_token_cannot_be_used_twice(client, sent_emails, fake_uow):
    token = extract_token(request_reset(client, sent_emails))

    first = client.post(
        "/api/v2/auth/reset-password", json={"token": token, "password": NEW_PASSWORD}
    )
    second = client.post(
        "/api/v2/auth/reset-password",
        json={"token": token, "password": "AnotherPass789!!"},
    )

    assert first.status_code == 200
    assert second.status_code == 400
    assert fake_uow.identities.advisor.password_hash is not None
    assert verify_password(NEW_PASSWORD, fake_uow.identities.advisor.password_hash)


def test_reset_rejects_expired_token(client, sent_emails, fake_uow, clock):
    token = extract_token(request_reset(client, sent_emails))
    clock["now"] = BASE_NOW + timedelta(minutes=31)

    response = client.post(
        "/api/v2/auth/reset-password", json={"token": token, "password": NEW_PASSWORD}
    )

    assert response.status_code == 400
    assert fake_uow.identities.advisor.password_hash is not None
    assert verify_password(OLD_PASSWORD, fake_uow.identities.advisor.password_hash)


def test_reset_rejects_unknown_token(client, fake_uow):
    response = client.post(
        "/api/v2/auth/reset-password",
        json={"token": "z" * 43, "password": NEW_PASSWORD},
    )

    assert response.status_code == 400
    assert fake_uow.identities.advisor.password_hash is not None
    assert verify_password(OLD_PASSWORD, fake_uow.identities.advisor.password_hash)


@pytest.mark.parametrize("bad_password", ["short", "a" * 11, "a" * 129])
def test_reset_enforces_password_requirements(
    client, sent_emails, fake_uow, bad_password
):
    token = extract_token(request_reset(client, sent_emails))

    response = client.post(
        "/api/v2/auth/reset-password", json={"token": token, "password": bad_password}
    )

    assert response.status_code == 422
    assert fake_uow.identities.tokens[0]["used_at"] is None
    assert fake_uow.identities.advisor.password_hash is not None
    assert verify_password(OLD_PASSWORD, fake_uow.identities.advisor.password_hash)
