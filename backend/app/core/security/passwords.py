# Below 50% AI-generated code
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import secrets

PASSWORD_HASH_ITERATIONS = 600_000


def _encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def _decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PASSWORD_HASH_ITERATIONS
    )
    return f"pbkdf2_sha256${PASSWORD_HASH_ITERATIONS}${_encode(salt)}${_encode(digest)}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algorithm, iterations, salt, expected_digest = stored_hash.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            _decode(salt),
            int(iterations),
        )
        return hmac.compare_digest(_encode(digest), expected_digest)
    except ValueError, TypeError:
        return False


async def hash_password_async(password: str) -> str:
    """Offloads PBKDF2 CPU work so async FastAPI workers stay responsive."""
    return await asyncio.to_thread(hash_password, password)


async def verify_password_async(password: str, stored_hash: str) -> bool:
    return await asyncio.to_thread(verify_password, password, stored_hash)


# constant-time dummy hash used on unknown-email logins to prevent timing enumeration.
DUMMY_PASSWORD_HASH = (
    f"pbkdf2_sha256${PASSWORD_HASH_ITERATIONS}"
    f"${_encode(b'\x00' * 16)}"
    f"${_encode(b'\x00' * 32)}"
)
