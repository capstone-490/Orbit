# Substantial AI assistance used; verified with backend unit tests.
# 50% or more AI-generated code
import json
from datetime import UTC, datetime

import httpx
import pytest

from app.api.v1.routers import priority_actions
from app.services import ai_gateway, ai_suggestions
from app.services.ai_gateway import AIGateway, OpenAICompatibleProvider
from app.services.ai_suggestions import _parse_suggestions, get_ai_gateway
from tests.ai_fakes import gateway_for

AI_ENV_VARS = [
    "AI_SUGGESTIONS_ENABLED",
    "AI_OLLAMA_BASE_URL",
    "AI_OLLAMA_MODEL",
    "AI_FALLBACK_BASE_URL",
    "AI_FALLBACK_MODEL",
    "AI_FALLBACK_API_KEY",
    "AI_BASE_URL",
    "AI_MODEL",
    "AI_API_KEY",
    "AI_TIMEOUT_SECONDS",
    "AI_MAX_RETRIES",
]


@pytest.fixture
def ai_env(monkeypatch):
    for name in AI_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


# --------------------------------------------------------------------------
# Feature flag
# --------------------------------------------------------------------------


def test_ai_is_disabled_by_default(ai_env):
    ai_env.setenv("AI_OLLAMA_BASE_URL", "http://localhost:11434")
    ai_env.setenv("AI_OLLAMA_MODEL", "llama3.2")

    assert get_ai_gateway() is None


def test_ai_stays_disabled_without_any_provider(ai_env):
    ai_env.setenv("AI_SUGGESTIONS_ENABLED", "true")

    assert get_ai_gateway() is None


def test_enabled_ai_returns_a_gateway(ai_env):
    ai_env.setenv("AI_SUGGESTIONS_ENABLED", "true")
    ai_env.setenv("AI_OLLAMA_BASE_URL", "http://localhost:11434")
    ai_env.setenv("AI_OLLAMA_MODEL", "llama3.2")

    assert isinstance(get_ai_gateway(), AIGateway)


# --------------------------------------------------------------------------
# Parsing the model's reply
# --------------------------------------------------------------------------


def test_parse_suggestions_ignores_code_fences():
    content = '```json\n{"suggestions": [{"follow_up_id": 1, "text": "Call."}]}\n```'

    assert _parse_suggestions(content) == [{"follow_up_id": 1, "text": "Call."}]


def test_parse_suggestions_defaults_to_empty_list():
    assert _parse_suggestions('{"other": true}') == []


def test_parse_suggestions_rejects_reply_without_json():
    with pytest.raises(ValueError, match="did not contain JSON"):
        _parse_suggestions("Sorry, I cannot help with that.")


def test_parse_suggestions_reads_json_wrapped_in_prose():
    content = (
        'Here you go: {"suggestions": [{"follow_up_id": 1, "text": "Call."}]} Done.'
    )

    assert _parse_suggestions(content) == [{"follow_up_id": 1, "text": "Call."}]


def test_parse_suggestions_accepts_a_bare_list():
    content = '[{"follow_up_id": 1, "text": "Call."}]'

    assert _parse_suggestions(content) == [{"follow_up_id": 1, "text": "Call."}]


def test_parse_suggestions_accepts_a_single_suggestion_object():
    content = '{"follow_up_id": 1, "text": "Call."}'

    assert _parse_suggestions(content) == [{"follow_up_id": 1, "text": "Call."}]


def test_parse_suggestions_rejects_non_list():
    with pytest.raises(TypeError, match="is not a list"):
        _parse_suggestions('{"suggestions": "Call the client."}')


# --------------------------------------------------------------------------
# Calling the AI service through the gateway
# --------------------------------------------------------------------------


class FakeResponse:
    def __init__(self, payload=None, status_code=200):
        self.payload = payload
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            request = httpx.Request("POST", "http://ai.test/chat/completions")
            raise httpx.HTTPStatusError(
                "AI request failed",
                request=request,
                response=httpx.Response(self.status_code, request=request),
            )

    def json(self):
        return self.payload


def chat_reply(content):
    return {"choices": [{"message": {"content": content}}]}


# --------------------------------------------------------------------------
# Router helper
# --------------------------------------------------------------------------


def test_today_uses_configured_timezone(monkeypatch):
    monkeypatch.setenv("ORBIT_TIMEZONE", "UTC")

    assert priority_actions._today() == datetime.now(UTC).date()


def test_suggestions_are_capped_at_five_and_300_characters():
    actions = [
        {
            "follow_up_id": index,
            "reason": f"Follow-up {index}",
            "priority": "High",
            "urgency_reason": "Overdue by 1 day",
        }
        for index in range(1, 8)
    ]

    class ManySuggestions:
        def suggest(self, items):
            return [
                {"follow_up_id": item["follow_up_id"], "text": "x" * 400}
                for item in items
            ]

    result = ai_suggestions.get_suggestions(actions, gateway_for(ManySuggestions()))

    assert result["status"] == "available"
    assert len(result["suggestions"]) == ai_suggestions.MAX_SUGGESTIONS
    assert all(
        len(s["text"]) == ai_suggestions.MAX_SUGGESTION_LENGTH
        for s in result["suggestions"]
    )


def test_suggestions_ask_the_gateway_for_json():
    class Fake:
        def suggest(self, items):
            return []

    gateway = gateway_for(Fake())

    ai_suggestions.get_suggestions(
        [
            {
                "follow_up_id": 1,
                "reason": "Call",
                "priority": "High",
                "urgency_reason": "Due today",
            }
        ],
        gateway,
    )

    assert gateway.providers[0].json_mode is True


def test_ai_request_masks_pii_and_restores_response(monkeypatch):
    action = {
        "follow_up_id": 1,
        "client_id": 42,
        "client_name": "Alice Smith",
        "client_email": "alice@example.com",
        "client_phone_number": "514-555-1234",
        "client_address": "123 Main Street",
        "reason": (
            "Contact Alice Smith at alice@example.com "
            "or 514-555-1234 at 123 Main Street."
        ),
        "priority": "High",
        "urgency_reason": "Due today",
    }

    def fake_post(url, **kwargs):
        content = kwargs["json"]["messages"][1]["content"]

        for field in (
            "client_name",
            "client_email",
            "client_phone_number",
            "client_address",
        ):
            assert action[field] not in content

        items = json.loads(content)

        assert "[NAME_" in items[0]["reason"]
        assert "[EMAIL_" in items[0]["reason"]
        assert "[PHONE_" in items[0]["reason"]
        assert "[ADDRESS_" in items[0]["reason"]

        return FakeResponse(
            chat_reply(
                json.dumps(
                    {
                        "suggestions": [
                            {
                                "follow_up_id": 1,
                                "text": items[0]["reason"],
                            }
                        ]
                    }
                )
            )
        )

    monkeypatch.setattr(ai_gateway.httpx, "post", fake_post)

    gateway = AIGateway(
        [OpenAICompatibleProvider("http://ai.test/v1", "model-x")], max_retries=0
    )

    result = ai_suggestions.get_suggestions([action], gateway)

    assert result["status"] == "available"
    assert result["suggestions"][0]["text"] == action["reason"]


def test_ai_suggestions_restore_correct_client_details():
    actions = [
        {
            "follow_up_id": 1,
            "client_name": "Alice Smith",
            "reason": "Call Alice Smith",
            "priority": "High",
            "urgency_reason": "Due today",
        },
        {
            "follow_up_id": 2,
            "client_name": "Bob Jones",
            "reason": "Call Bob Jones",
            "priority": "High",
            "urgency_reason": "Due today",
        },
    ]

    class EchoProvider:
        def suggest(self, items):
            assert "Alice Smith" not in repr(items)
            assert "Bob Jones" not in repr(items)
            assert items[0]["reason"] != items[1]["reason"]

            return [
                {
                    "follow_up_id": item["follow_up_id"],
                    "text": item["reason"],
                }
                for item in items
            ]

    result = ai_suggestions.get_suggestions(actions, gateway_for(EchoProvider()))

    assert result["suggestions"] == [
        {"follow_up_id": 1, "text": "Call Alice Smith"},
        {"follow_up_id": 2, "text": "Call Bob Jones"},
    ]


def test_ai_cannot_restore_another_follow_ups_placeholder():
    actions = [
        {
            "follow_up_id": 1,
            "client_name": "Alice Smith",
            "reason": "Call Alice Smith",
            "priority": "High",
            "urgency_reason": "Due today",
        },
        {
            "follow_up_id": 2,
            "client_name": "Bob Jones",
            "reason": "Call Bob Jones",
            "priority": "High",
            "urgency_reason": "Due today",
        },
    ]

    class SwappedProvider:
        def suggest(self, items):
            return [
                {
                    "follow_up_id": 1,
                    "text": items[1]["reason"],
                },
                {
                    "follow_up_id": 2,
                    "text": items[0]["reason"],
                },
            ]

    result = ai_suggestions.get_suggestions(actions, gateway_for(SwappedProvider()))

    assert result["status"] == "available"
    assert result["suggestions"] == []


def test_ai_provider_error_does_not_leak_pii(caplog):
    action = {
        "follow_up_id": 1,
        "client_name": "Alice Smith",
        "reason": "Call Alice Smith",
        "priority": "High",
        "urgency_reason": "Due today",
    }

    sensitive_values = [
        "Alice Smith",
        "alice@example.com",
        "514-555-1234",
        "123 Main Street",
    ]

    class FailingProvider:
        def suggest(self, items):
            raise RuntimeError(" ".join(sensitive_values))

    with caplog.at_level("WARNING"):
        result = ai_suggestions.get_suggestions(
            [action], gateway_for(FailingProvider())
        )

    assert result == {
        "status": "unavailable",
        "suggestions": [],
    }

    for value in sensitive_values:
        assert value not in caplog.text
        assert value not in repr(result)

    assert "AI suggestions unavailable" in caplog.text


def test_ai_provider_not_called_when_masking_fails(monkeypatch):
    action = {
        "follow_up_id": 1,
        "reason": "Call Alice Smith",
        "priority": "High",
        "urgency_reason": "Due today",
    }

    def fail_masking(*args, **kwargs):
        raise RuntimeError("Masking failed")

    monkeypatch.setattr(
        ai_suggestions.MaskingContext,
        "mask",
        fail_masking,
    )

    class TrackingProvider:
        called = False

        def suggest(self, items):
            self.called = True
            return []

    provider = TrackingProvider()

    result = ai_suggestions.get_suggestions([action], gateway_for(provider))

    assert provider.called is False
    assert result == {
        "status": "unavailable",
        "suggestions": [],
    }


def test_suggestion_with_an_invented_placeholder_is_dropped():
    actions = [
        {
            "follow_up_id": 1,
            "client_name": "Alice Smith",
            "reason": "Call Alice Smith",
            "priority": "High",
            "urgency_reason": "Due today",
        },
        {
            "follow_up_id": 2,
            "reason": "Review the sample budget worksheet",
            "priority": "High",
            "urgency_reason": "Due today",
        },
    ]

    class InventingProvider:
        def suggest(self, items):
            return [
                {"follow_up_id": 1, "text": items[0]["reason"]},
                {
                    "follow_up_id": 2,
                    "text": "Review the worksheet by [DATE_6b58ddb1438048f3_3]",
                },
            ]

    result = ai_suggestions.get_suggestions(actions, gateway_for(InventingProvider()))

    assert result["suggestions"] == [{"follow_up_id": 1, "text": "Call Alice Smith"}]
