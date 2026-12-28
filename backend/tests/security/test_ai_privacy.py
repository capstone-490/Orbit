# Substantial AI assistance used.

import httpx
import pytest

from app.core.security.anonymizer import MaskingContext
from app.services.ai_gateway import (
    AIGateway,
    AIGatewayError,
    OllamaProvider,
    OpenAICompatibleProvider,
)
from app.services.ai_suggestions import get_suggestions
from tests.security.privacy_assertions import assert_no_pii


@pytest.fixture
def privacy_gateway():
    return AIGateway(
        [
            OllamaProvider(
                base_url="http://ai.test",
                model="test-ollama",
            ),
            OpenAICompatibleProvider(
                base_url="http://ai.test/v1",
                model="test-fallback",
            ),
        ],
        timeout=3,
        max_retries=1,
        sleep=lambda _seconds: None,
    )


def build_private_payload(clients):
    """Include known PII in realistic free-text input."""
    return [
        {
            "follow_up_id": index,
            "reason": (
                f"Contact {client['name']} at "
                f"{client['email']} or "
                f"{client['phone_number']}. "
                f"Address: {client['address']}. "
                f"Occupation: {client['occupation']}. "
                f"SIN: {client.get('sin', '')}."
            ),
        }
        for index, client in enumerate(clients, start=1)
    ]


def assert_requests_are_private(requests, clients):
    """Prevent vacuous passes when no request was captured."""
    assert requests, "No outgoing AI requests were captured"

    for request in requests:
        assert_no_pii(request, clients)


@pytest.mark.parametrize(
    ("statuses", "expected_paths"),
    [
        (
            [200],
            ["/api/chat"],
        ),
        (
            [503, 200],
            ["/api/chat", "/api/chat"],
        ),
        (
            [503, 503, 200],
            [
                "/api/chat",
                "/api/chat",
                "/v1/chat/completions",
            ],
        ),
        (
            [503, 503, 503, 200],
            [
                "/api/chat",
                "/api/chat",
                "/v1/chat/completions",
                "/v1/chat/completions",
            ],
        ),
    ],
    ids=[
        "ollama",
        "ollama-retry",
        "fallback",
        "fallback-retry",
    ],
)
def test_every_provider_attempt_is_private(
    privacy_gateway,
    privacy_clients,
    captured_ai_requests,
    ai_response_statuses,
    statuses,
    expected_paths,
):
    ai_response_statuses.extend(statuses)

    result = privacy_gateway.complete(
        system_prompt="Suggest the next follow-up action.",
        payload=build_private_payload(privacy_clients),
        masker=MaskingContext(privacy_clients),
        json_mode=True,
    )

    assert result == '{"suggestions": []}'

    actual_paths = [httpx.URL(request["url"]).path for request in captured_ai_requests]

    assert actual_paths == expected_paths

    assert_requests_are_private(
        captured_ai_requests,
        privacy_clients,
    )


def test_all_failed_provider_attempts_are_private(
    privacy_gateway,
    privacy_clients,
    captured_ai_requests,
    ai_response_statuses,
):
    ai_response_statuses.extend([503, 503, 503, 503])

    with pytest.raises(AIGatewayError):
        privacy_gateway.complete(
            system_prompt="Suggest a follow-up action.",
            payload=build_private_payload(privacy_clients),
            masker=MaskingContext(privacy_clients),
        )

    assert len(captured_ai_requests) == 4

    assert_requests_are_private(
        captured_ai_requests,
        privacy_clients,
    )


def test_missing_masker_blocks_outgoing_request(
    privacy_gateway,
    privacy_clients,
    captured_ai_requests,
):
    with pytest.raises(AIGatewayError, match="unmasked"):
        privacy_gateway.complete(
            system_prompt="Suggest a follow-up action.",
            payload=build_private_payload(privacy_clients),
            masker=None,
        )

    assert not captured_ai_requests


def test_masking_bypass_is_detected(
    privacy_gateway,
    privacy_clients,
    captured_ai_requests,
    monkeypatch,
):
    # Bypass the real masking implementation.
    monkeypatch.setattr(
        MaskingContext,
        "mask",
        lambda self, value: value,
    )

    # Use a name rather than an email or phone because the
    # gateway's secondary regex check would block those.
    privacy_gateway.complete(
        system_prompt="Suggest a follow-up action.",
        payload={"reason": privacy_clients[0]["name"]},
        masker=MaskingContext(privacy_clients),
    )

    assert len(captured_ai_requests) == 1

    with pytest.raises(AssertionError, match="name") as exc:
        assert_requests_are_private(
            captured_ai_requests,
            privacy_clients,
        )

    assert privacy_clients[0]["name"] not in str(exc.value)


def test_regex_guard_blocks_unmasked_email(
    privacy_gateway,
    privacy_clients,
    captured_ai_requests,
    monkeypatch,
):
    monkeypatch.setattr(
        MaskingContext,
        "mask",
        lambda self, value: value,
    )

    with pytest.raises(AIGatewayError, match="unmasked"):
        privacy_gateway.complete(
            system_prompt="Suggest a follow-up action.",
            payload={"reason": privacy_clients[0]["email"]},
            masker=MaskingContext(privacy_clients),
        )

    assert not captured_ai_requests


def test_ai_suggestions_do_not_leak_client_pii(
    privacy_gateway,
    privacy_clients,
    captured_ai_requests,
):
    actions = [
        {
            "follow_up_id": index,
            "client_name": client["name"],
            "client_email": client["email"],
            "client_phone_number": client["phone_number"],
            "client_address": client["address"],
            "reason": (
                f"Contact {client['name']} at "
                f"{client['email']} or "
                f"{client['phone_number']}. "
                f"Address: {client['address']}."
            ),
            "financial_planning_stage": "Financial Plan",
            "priority": "High",
            "urgency_reason": "Overdue",
        }
        for index, client in enumerate(privacy_clients, start=1)
    ]

    result = get_suggestions(actions, privacy_gateway)

    assert result["status"] == "available"

    assert_requests_are_private(
        captured_ai_requests,
        privacy_clients,
    )


def test_blocks_unexpected_external_request(captured_ai_requests):
    with pytest.raises(
        AssertionError,
        match="Unexpected external HTTP request",
    ):
        httpx.post("https://unexpected.test")


@pytest.mark.asyncio
async def test_captures_async_ai_request(captured_ai_requests):
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "http://ai.test/v1/chat/completions",
            json={"messages": []},
        )

    assert response.status_code == 200
    assert len(captured_ai_requests) == 1


@pytest.mark.parametrize(
    "location",
    ["system_prompt", "dictionary_key", "date_of_birth"],
)
def test_gateway_protects_additional_pii_locations(
    privacy_gateway,
    privacy_clients,
    captured_ai_requests,
    location,
):
    client = privacy_clients[0]

    system_prompt = "Suggest a follow-up action."
    payload = {"reason": "Review the financial plan."}

    if location == "system_prompt":
        system_prompt = f"Prepare advice for {client['name']}."
    elif location == "dictionary_key":
        payload = {client["name"]: "Review the financial plan."}
    elif location == "date_of_birth":
        payload = {"reason": f"Born on {client['date_of_birth']}."}

    if location == "system_prompt":
        with pytest.raises(
            AIGatewayError,
            match="Refusing to send an unmasked AI request",
        ):
            privacy_gateway.complete(
                system_prompt=system_prompt,
                payload=payload,
                masker=MaskingContext(privacy_clients),
            )

        assert captured_ai_requests == []
        return

    privacy_gateway.complete(
        system_prompt=system_prompt,
        payload=payload,
        masker=MaskingContext(privacy_clients),
    )

    assert_requests_are_private(
        captured_ai_requests,
        privacy_clients,
    )


def test_ai_suggestions_protect_client_occupation(
    privacy_gateway,
    privacy_clients,
    captured_ai_requests,
):
    client = privacy_clients[0]

    actions = [
        {
            "follow_up_id": 1,
            "client_name": client["name"],
            "client_email": client["email"],
            "client_phone_number": client["phone_number"],
            "client_address": client["address"],
            "client_occupation": client["occupation"],
            "reason": (f"Discuss retirement planning with the {client['occupation']}."),
            "financial_planning_stage": "Financial Plan",
            "priority": "High",
            "urgency_reason": "Overdue",
        }
    ]

    result = get_suggestions(actions, privacy_gateway)

    assert result["status"] == "available"

    assert_requests_are_private(
        captured_ai_requests,
        privacy_clients,
    )


def test_client_name_is_masked_before_provider_request(
    privacy_gateway,
    privacy_clients,
    captured_ai_requests,
):
    client = privacy_clients[0]

    privacy_gateway.complete(
        system_prompt="Suggest a follow-up action.",
        payload={"reason": f"Contact {client['name']}."},
        masker=MaskingContext(privacy_clients),
    )

    assert len(captured_ai_requests) == 1

    assert_requests_are_private(
        captured_ai_requests,
        privacy_clients,
    )
