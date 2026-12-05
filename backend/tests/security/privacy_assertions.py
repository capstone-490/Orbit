# Substantial AI assistance used.

import json
import re
from collections.abc import Iterable
from typing import Any

PII_FIELDS = (
    "name",
    "email",
    "phone_number",
    "address",
    "occupation",
    "sin",
    "date_of_birth",
)


def _iter_text(value: Any) -> Iterable[str]:
    """Extract text from nested request payloads, including dictionary keys."""
    if isinstance(value, dict):
        for key, item in value.items():
            yield from _iter_text(key)
            yield from _iter_text(item)

    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _iter_text(item)

    elif isinstance(value, bytes):
        yield from _iter_text(value.decode("utf-8"))

    elif isinstance(value, str):
        yield value

        # AI providers may embed serialized JSON inside message content.
        try:
            decoded = json.loads(value)
        except json.JSONDecodeError:
            return

        if isinstance(decoded, (dict, list)):
            yield from _iter_text(decoded)

    elif value is not None:
        yield str(value)


def _normalize(value: str) -> str:
    """Normalize capitalization and whitespace."""
    return " ".join(value.casefold().split())


def _contains_pii(text: str, original: str, field: str) -> bool:
    if field in {"phone_number", "sin"}:
        digits = re.sub(r"\D", "", original)

        if digits:
            pattern = r"[\s().+\-]*".join(re.escape(d) for d in digits)

            if re.search(pattern, text):
                return True

    return _normalize(original) in _normalize(text)


def find_pii_leaks(
    payload: Any,
    clients: Iterable[dict[str, Any]],
) -> set[str]:
    """Return the names of client fields found in an outgoing payload."""
    texts = tuple(_iter_text(payload))
    leaked_fields: set[str] = set()

    for client in clients:
        for field in PII_FIELDS:
            original = client.get(field)

            if original is None or not str(original).strip():
                continue

            if any(_contains_pii(text, str(original), field) for text in texts):
                leaked_fields.add(field)

    return leaked_fields


def assert_no_pii(
    payload: Any,
    clients: Iterable[dict[str, Any]],
) -> None:
    """Fail without exposing the original personal information."""
    leaked_fields = find_pii_leaks(payload, clients)

    if leaked_fields:
        fields = ", ".join(sorted(leaked_fields))
        raise AssertionError(f"Client PII leaked in outgoing AI request: {fields}")
