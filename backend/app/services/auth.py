# 50% or more AI-generated code
from __future__ import annotations

import asyncio
import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import uuid7

from app.core.config import settings
from app.core.security.passwords import (
    DUMMY_PASSWORD_HASH,
    hash_password_async,
    verify_password_async,
)
from app.dependencies.authentication import AuthPrincipal, create_access_token
from app.domain.entities import AdvisorSessionRecord, AuthzTupleSpec
from app.domain.exceptions import (
    AuthenticationError,
    InvalidCredentialsError,
    InvalidResetTokenError,
)
from app.domain.uow import AbstractUnitOfWork
from app.services.email import send_email

RESET_TOKEN_TTL_MINUTES = 30


def _hash_reset_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class LoginResult:
    access_token: str
    principal: AuthPrincipal
    session: AdvisorSessionRecord


class AuthService:
    def __init__(self, uow: AbstractUnitOfWork) -> None:
        self._uow = uow

    async def register_advisor(
        self,
        *,
        display_name: str,
        email: str,
        password: str,
        organization_name: str | None = None,
        timezone: str = "America/Toronto",
        now: datetime | None = None,
        booking_token_prefix: str | None = None,
    ) -> AdvisorSessionRecord:
        password_hash = await hash_password_async(password)
        identity_id = uuid7()
        org_id = uuid7()
        sub_id = uuid7()
        mem_id = uuid7()
        profile_id = uuid7()
        org_name = (organization_name or f"{display_name.strip()}'s Practice").strip()
        effective_now = now or datetime.now(UTC)

        async with self._uow as uow:
            # Global identity + organization bootstrap requires bypass until org_id exists.
            await uow.set_tenant_context(
                None, bypass_rls=True, actor_id=identity_id, actor_type="platform"
            )
            record = await uow.identities.provision_local_advisor(
                identity_id=identity_id,
                organization_id=org_id,
                subscription_id=sub_id,
                membership_id=mem_id,
                advisor_profile_id=profile_id,
                email=email,
                display_name=display_name,
                organization_name=org_name,
                timezone=timezone,
                password_hash=password_hash,
            )

            # Scope remaining tenant writes and audit_events to the newly created org.
            await uow.set_tenant_context(
                org_id, actor_id=mem_id, actor_type="membership"
            )

            await uow.schedules.ensure_advisor_defaults(
                organization_id=org_id,
                subscription_id=sub_id,
                advisor_membership_id=mem_id,
                display_name=record.display_name,
                timezone=timezone,
                now=effective_now,
                token_prefix=booking_token_prefix,
            )

            # enqueue OpenFGA tuples
            await uow.outbox.enqueue_tuple_upserts(
                organization_id=org_id,
                aggregate_type="membership",
                aggregate_id=mem_id,
                tuples=[
                    AuthzTupleSpec(
                        user_key=f"membership:{mem_id}",
                        relation="owner",
                        object_key=f"organization:{org_id}",
                    ),
                    AuthzTupleSpec(
                        user_key=f"organization:{org_id}",
                        relation="organization",
                        object_key=f"membership:{mem_id}",
                    ),
                    AuthzTupleSpec(
                        user_key=f"membership:{mem_id}",
                        relation="member_self",
                        object_key=f"membership:{mem_id}",
                    ),
                    AuthzTupleSpec(
                        user_key=f"organization:{org_id}",
                        relation="organization",
                        object_key=f"subscription:{sub_id}",
                    ),
                ],
            )
            await uow.commit()
            return record

    async def login(self, *, email: str, password: str) -> LoginResult:
        async with self._uow as uow:
            await uow.set_tenant_context(None, bypass_rls=True, actor_type="system")
            record = await uow.identities.get_local_advisor_by_email(email)

        stored_hash = (
            record.password_hash
            if record is not None and record.password_hash
            else DUMMY_PASSWORD_HASH
        )
        password_ok = await verify_password_async(password, stored_hash)
        if record is None or not password_ok:
            raise InvalidCredentialsError("Invalid email or password.")

        principal = AuthPrincipal(
            identity_id=record.identity_id,
            organization_id=record.organization_id,
            subscription_id=record.subscription_id,
            membership_id=record.membership_id,
            email=record.email,
        )
        return LoginResult(
            access_token=create_access_token(principal),
            principal=principal,
            session=record,
        )

    async def issue_session_for_verified_email(self, email: str) -> LoginResult:
        async with self._uow as uow:
            await uow.set_tenant_context(None, bypass_rls=True, actor_type="system")
            record = await uow.identities.get_local_advisor_by_email(email)
        if record is None:
            raise AuthenticationError("No matching v2 advisor account found.")
        principal = AuthPrincipal(
            identity_id=record.identity_id,
            organization_id=record.organization_id,
            subscription_id=record.subscription_id,
            membership_id=record.membership_id,
            email=record.email,
        )
        return LoginResult(
            access_token=create_access_token(principal),
            principal=principal,
            session=record,
        )

    async def get_me(self, principal: AuthPrincipal) -> AdvisorSessionRecord:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            record = await uow.identities.get_advisor_session_by_membership(
                organization_id=principal.organization_id,
                membership_id=principal.membership_id,
                subscription_id=principal.subscription_id,
            )
            if record is None:
                raise AuthenticationError("Session is no longer active.")
            return record

    async def forgot_password(self, *, email: str, now: datetime) -> None:
        email_payload: dict[str, str] | None = None
        async with self._uow as uow:
            await uow.set_tenant_context(None, bypass_rls=True, actor_type="system")
            record = await uow.identities.get_local_advisor_by_email(email)
            if record is not None:
                raw_token = secrets.token_urlsafe(32)
                expires_at = now + timedelta(minutes=RESET_TOKEN_TTL_MINUTES)
                await uow.identities.replace_password_reset_token(
                    identity_id=record.identity_id,
                    token_hash=_hash_reset_token(raw_token),
                    expires_at=expires_at,
                )
                await uow.commit()
                reset_link = f"{settings.FRONTEND_URL}/reset-password?token={raw_token}"
                email_payload = {
                    "to": record.email,
                    "subject": "Reset your Orbit password",
                    "body": (
                        f"Hi {record.display_name},\n\n"
                        "We received a request to reset your Orbit password. "
                        f"Use the link below within {RESET_TOKEN_TTL_MINUTES} minutes:\n\n"
                        f"{reset_link}\n\n"
                        "If you did not request this, you can safely ignore this email."
                    ),
                }

        # Always send email outside the DB transaction (offloaded from event loop).
        if email_payload is not None:
            await asyncio.to_thread(
                send_email,
                to=email_payload["to"],
                subject=email_payload["subject"],
                body=email_payload["body"],
            )

    async def validate_reset_token(self, *, raw_token: str, now: datetime) -> None:
        async with self._uow as uow:
            await uow.set_tenant_context(None, bypass_rls=True, actor_type="system")
            valid = await uow.identities.is_reset_token_valid(
                token_hash=_hash_reset_token(raw_token),
                now=now,
            )
        if not valid:
            raise InvalidResetTokenError("This reset link is invalid or has expired.")

    async def reset_password(
        self, *, raw_token: str, new_password: str, now: datetime
    ) -> None:
        new_hash = await hash_password_async(new_password)
        async with self._uow as uow:
            await uow.set_tenant_context(None, bypass_rls=True, actor_type="system")
            identity_id = await uow.identities.consume_reset_token_and_update_password(
                token_hash=_hash_reset_token(raw_token),
                new_password_hash=new_hash,
                now=now,
            )
            if identity_id is None:
                raise InvalidResetTokenError(
                    "This reset link is invalid or has expired."
                )
            await uow.commit()
