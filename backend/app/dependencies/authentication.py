# 50% or more AI-generated code
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from collections.abc import Mapping
from dataclasses import dataclass
from uuid import UUID

from fastapi import Cookie, Header

from app.core.config import settings
from app.domain.exceptions import AuthenticationError

TOKEN_LIFETIME_SECONDS = 60 * 60


@dataclass(frozen=True, slots=True)
class AuthPrincipal:
    """Authenticated tenant-scoped advisor context extracted from JWT."""

    identity_id: UUID
    organization_id: UUID
    subscription_id: UUID
    membership_id: UUID
    email: str

    @property
    def actor_type(self) -> str:
        return "membership"

    @property
    def actor_id(self) -> UUID:
        return self.membership_id


def create_access_token(principal: AuthPrincipal) -> str:
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": str(principal.identity_id),
        "org_id": str(principal.organization_id),
        "sub_id": str(principal.subscription_id),
        "mem_id": str(principal.membership_id),
        "email": principal.email,
        "iat": now,
        "exp": now + TOKEN_LIFETIME_SECONDS,
    }
    signing_input = f"{_encode_json(header)}.{_encode_json(payload)}"
    signature = hmac.new(_secret(), signing_input.encode(), hashlib.sha256).digest()
    return f"{signing_input}.{_encode(signature)}"


def decode_access_token(token: str) -> AuthPrincipal:
    try:
        header_part, payload_part, signature_part = token.split(".")
        signing_input = f"{header_part}.{payload_part}"
        expected_signature = hmac.new(
            _secret(), signing_input.encode(), hashlib.sha256
        ).digest()
        if not hmac.compare_digest(_decode(signature_part), expected_signature):
            raise ValueError("Invalid signature")

        header = json.loads(_decode(header_part))
        payload = json.loads(_decode(payload_part))
        if header != {"alg": "HS256", "typ": "JWT"}:
            raise ValueError("Invalid token header")
        if int(payload["exp"]) <= int(time.time()):
            raise ValueError("Expired token")

        return AuthPrincipal(
            identity_id=UUID(payload["sub"]),
            organization_id=UUID(payload["org_id"]),
            subscription_id=UUID(payload["sub_id"]),
            membership_id=UUID(payload["mem_id"]),
            email=str(payload["email"]),
        )
    except KeyError, TypeError, ValueError, json.JSONDecodeError, RuntimeError:
        raise AuthenticationError("Not authenticated.") from None


async def get_optional_principal(
    authorization: str | None = Header(default=None),
    session_token: str | None = Cookie(
        default=None, alias=settings.V2_SESSION_COOKIE_NAME
    ),
) -> AuthPrincipal | None:
    if authorization and authorization.startswith("Bearer "):
        token = authorization[7:].strip()
    elif session_token:
        token = session_token
    else:
        return None
    try:
        return decode_access_token(token)
    except AuthenticationError:
        return None


def get_current_principal(
    authorization: str | None = Header(default=None),
    session_token: str | None = Cookie(
        default=None, alias=settings.V2_SESSION_COOKIE_NAME
    ),
) -> AuthPrincipal:
    if authorization and authorization.startswith("Bearer "):
        token = authorization[7:].strip()
    elif session_token:
        token = session_token
    else:
        raise AuthenticationError("Not authenticated.")
    return decode_access_token(token)


# convenience alias so routers can migrate cleanly
get_current_advisor = get_current_principal


def _encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def _decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _encode_json(value: Mapping[str, object]) -> str:
    return _encode(json.dumps(value, separators=(",", ":"), sort_keys=True).encode())


def validate_auth_secret() -> bytes:
    secret = settings.ORBIT_AUTH_SECRET.encode()
    if len(secret) < 32:
        raise RuntimeError("ORBIT_AUTH_SECRET must contain at least 32 bytes")
    return secret


_secret = validate_auth_secret
