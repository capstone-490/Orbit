# Substantial AI assistance used.

from dataclasses import asdict
from typing import Any

import httpx
import pytest

from scripts.synthetic.fixtures import CLIENT_FIXTURES


def to_privacy_client(row: dict[str, Any]) -> dict[str, Any]:
    """Normalize synthetic client fields for the masking context."""
    return {
        "id": str(row["id"]),
        "name": row["display_name"],
        "email": row["email"],
        "phone_number": row["phone"],
        "address": row["address"],
        "occupation": row["occupation"],
        "date_of_birth": row["date_of_birth"].isoformat(),
    }


@pytest.fixture
def privacy_clients() -> list[dict[str, Any]]:
    """Return deterministic fictional clients."""
    clients = [to_privacy_client(asdict(client)) for client in CLIENT_FIXTURES]

    # Synthetic SIN used exclusively for regression testing.
    clients[0]["sin"] = "000-000-001"

    return clients


@pytest.fixture
def ai_response_statuses() -> list[int]:
    """Optional sequence of HTTP statuses for provider failure tests."""
    return []


@pytest.fixture
def captured_ai_requests(
    monkeypatch: pytest.MonkeyPatch,
    ai_response_statuses: list[int],
) -> list[dict[str, Any]]:
    """Capture outgoing HTTPX requests without contacting real providers."""
    captured: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(
            {
                "method": request.method,
                "url": str(request.url),
                "headers": dict(request.headers),
                "body": request.content,
            }
        )

        if request.url.host != "ai.test":
            raise AssertionError("Unexpected external HTTP request")

        status = ai_response_statuses.pop(0) if ai_response_statuses else 200

        if status != 200:
            return httpx.Response(
                status,
                json={"error": "Simulated provider failure"},
            )

        content = '{"suggestions": []}'

        if request.url.path == "/api/chat":
            return httpx.Response(
                200,
                json={"message": {"content": content}},
            )

        if request.url.path.endswith("/chat/completions"):
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": content}}]},
            )

        raise AssertionError("Unexpected AI endpoint")

    transport = httpx.MockTransport(handler)

    def capture_sync(
        self: httpx.HTTPTransport,
        request: httpx.Request,
    ) -> httpx.Response:
        return transport.handle_request(request)

    async def capture_async(
        self: httpx.AsyncHTTPTransport,
        request: httpx.Request,
    ) -> httpx.Response:
        return await transport.handle_async_request(request)

    monkeypatch.setattr(
        httpx.HTTPTransport,
        "handle_request",
        capture_sync,
    )
    monkeypatch.setattr(
        httpx.AsyncHTTPTransport,
        "handle_async_request",
        capture_async,
    )

    return captured
