# Substantial AI assistance used; verified with backend unit tests.
# 50% or more AI-generated code
"""Tests for the AI gateway: providers, fallback, retries, masking, config."""

import json
import re
from pathlib import Path

import httpx
import pytest

from app.core.security.anonymizer import MaskingContext
from app.services import ai_gateway
from app.services.ai_gateway import (
    AIGateway,
    AIGatewayError,
    OllamaProvider,
    OpenAICompatibleProvider,
    ProviderError,
    build_ai_gateway,
)

CLIENT = {
    "name": "Alice Smith",
    "email": "alice@example.com",
    "phone_number": "514-555-1234",
    "address": "123 Main Street",
}
SENSITIVE_VALUES = list(CLIENT.values())
PAYLOAD = [
    {
        "follow_up_id": 1,
        "reason": "Call Alice Smith at 514-555-1234 or alice@example.com "
        "about 123 Main Street",
    }
]

GATEWAY_ENV_VARS = [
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
def gateway_env(monkeypatch):
    for name in GATEWAY_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def masker():
    return MaskingContext([CLIENT])


class ScriptedProvider:
    """Fake provider that replays a script of results or errors."""

    def __init__(self, name, *script):
        self.name = name
        self.model = f"{name}-model"
        self.script = list(script)
        self.calls = []

    def complete(self, messages, timeout, json_mode=False):
        self.calls.append(
            {"messages": messages, "timeout": timeout, "json_mode": json_mode}
        )
        step = self.script.pop(0) if self.script else "ok"
        if isinstance(step, Exception):
            raise step
        return step


def make_gateway(*providers, max_retries=0, timeout=5.0, sleeps=None):
    return AIGateway(
        providers,
        timeout=timeout,
        max_retries=max_retries,
        sleep=(sleeps.append if sleeps is not None else lambda _seconds: None),
    )


def sent_user_content(provider, call=0):
    return provider.calls[call]["messages"][1]["content"]


# --------------------------------------------------------------------------
# Masking is applied before every request
# --------------------------------------------------------------------------


def test_payload_is_masked_before_reaching_the_provider():
    provider = ScriptedProvider("ollama", "reply")

    make_gateway(provider).complete(
        system_prompt="system", payload=PAYLOAD, masker=masker()
    )

    content = sent_user_content(provider)
    for value in SENSITIVE_VALUES:
        assert value not in content
    for kind in ("NAME", "EMAIL", "PHONE", "ADDRESS"):
        assert f"[{kind}_" in content


def test_every_attempt_and_fallback_receives_the_masked_payload():
    timeout = ProviderError("timeout", retryable=True)
    ollama = ScriptedProvider("ollama", timeout, timeout)
    fallback = ScriptedProvider("openai-compatible", "reply")

    make_gateway(ollama, fallback, max_retries=1).complete(
        system_prompt="system", payload=PAYLOAD, masker=masker()
    )

    sent = [call["messages"][1]["content"] for call in ollama.calls + fallback.calls]
    assert len(sent) == 3
    for content in sent:
        for value in SENSITIVE_VALUES:
            assert value not in content


def test_request_without_masker_is_refused():
    provider = ScriptedProvider("ollama", "reply")

    with pytest.raises(AIGatewayError):
        make_gateway(provider).complete(
            system_prompt="system", payload=PAYLOAD, masker=None
        )

    assert provider.calls == []


def test_unmasked_personal_data_is_blocked_before_sending():
    class LeakyMasker:
        def mask(self, value):
            return value

    provider = ScriptedProvider("ollama", "reply")

    with pytest.raises(AIGatewayError):
        make_gateway(provider).complete(
            system_prompt="system", payload=PAYLOAD, masker=LeakyMasker()
        )

    assert provider.calls == []


@pytest.mark.parametrize(
    "leak",
    ["alice@example.com", "514-555-1234", "SIN 046 454 286"],
    ids=["email", "phone", "sin"],
)
def test_personal_data_in_the_system_prompt_is_blocked(leak, caplog):
    provider = ScriptedProvider("ollama", "reply")

    with caplog.at_level("WARNING"), pytest.raises(AIGatewayError):
        make_gateway(provider).complete(
            system_prompt=f"You are helping the client reachable at {leak}.",
            payload=PAYLOAD,
            masker=masker(),
        )

    assert provider.calls == []
    blocked = [r for r in caplog.records if "AI request blocked" in r.getMessage()]
    assert [r.role for r in blocked] == ["system"]
    assert leak not in caplog.text


def test_masking_failure_stops_the_request():
    class BrokenMasker:
        def mask(self, value):
            raise RuntimeError("masking failed")

    provider = ScriptedProvider("ollama", "reply")

    with pytest.raises(RuntimeError):
        make_gateway(provider).complete(
            system_prompt="system", payload=PAYLOAD, masker=BrokenMasker()
        )

    assert provider.calls == []


def test_reply_placeholders_can_be_restored_by_the_caller():
    context = masker()

    class EchoProvider(ScriptedProvider):
        def complete(self, messages, timeout, json_mode=False):
            return json.loads(messages[1]["content"])[0]["reason"]

    reply = make_gateway(EchoProvider("ollama")).complete(
        system_prompt="system", payload=PAYLOAD, masker=context
    )

    assert "Alice Smith" not in reply
    assert context.restore(reply) == PAYLOAD[0]["reason"]


# --------------------------------------------------------------------------
# Provider order, fallback and retries
# --------------------------------------------------------------------------


def test_ollama_answers_when_it_is_running():
    ollama = ScriptedProvider("ollama", "from ollama")
    fallback = ScriptedProvider("openai-compatible", "from fallback")

    reply = make_gateway(ollama, fallback).complete(
        system_prompt="system", payload=[], masker=masker()
    )

    assert reply == "from ollama"
    assert fallback.calls == []


def test_falls_back_when_ollama_is_down(caplog):
    ollama = ScriptedProvider("ollama", ProviderError("connection", retryable=True))
    fallback = ScriptedProvider("openai-compatible", "from fallback")

    with caplog.at_level("INFO"):
        reply = make_gateway(ollama, fallback).complete(
            system_prompt="system", payload=[], masker=masker()
        )

    assert reply == "from fallback"
    assert "AI gateway falling back to next provider" in caplog.text


def test_transient_errors_are_retried_with_backoff():
    sleeps = []
    ollama = ScriptedProvider(
        "ollama", ProviderError("http_503", retryable=True), "second try"
    )

    reply = make_gateway(ollama, max_retries=2, sleeps=sleeps).complete(
        system_prompt="system", payload=[], masker=masker()
    )

    assert reply == "second try"
    assert len(ollama.calls) == 2
    assert sleeps == [ai_gateway.RETRY_BACKOFF_SECONDS]


def test_non_retryable_errors_go_straight_to_the_fallback():
    ollama = ScriptedProvider("ollama", ProviderError("http_404", retryable=False))
    fallback = ScriptedProvider("openai-compatible", "from fallback")

    reply = make_gateway(ollama, fallback, max_retries=3).complete(
        system_prompt="system", payload=[], masker=masker()
    )

    assert reply == "from fallback"
    assert len(ollama.calls) == 1


def test_clean_error_when_every_provider_is_down():
    ollama = ScriptedProvider("ollama", ProviderError("connection", retryable=True))
    fallback = ScriptedProvider(
        "openai-compatible", ProviderError("timeout", retryable=True)
    )

    with pytest.raises(AIGatewayError) as error:
        make_gateway(ollama, fallback).complete(
            system_prompt="system", payload=[], masker=masker()
        )

    assert str(error.value) == "AI providers are unavailable."


def test_configured_timeout_is_passed_to_every_provider_call():
    ollama = ScriptedProvider("ollama", ProviderError("timeout", retryable=True))
    fallback = ScriptedProvider("openai-compatible", "ok")

    make_gateway(ollama, fallback, timeout=0.01).complete(
        system_prompt="system", payload=[], masker=masker()
    )

    assert [call["timeout"] for call in ollama.calls + fallback.calls] == [0.01, 0.01]


@pytest.mark.parametrize("json_mode", [False, True])
def test_json_mode_is_passed_to_every_provider_call(json_mode):
    ollama = ScriptedProvider("ollama", ProviderError("timeout", retryable=True))
    fallback = ScriptedProvider("openai-compatible", "{}")

    make_gateway(ollama, fallback).complete(
        system_prompt="system", payload=[], masker=masker(), json_mode=json_mode
    )

    assert [call["json_mode"] for call in ollama.calls + fallback.calls] == [
        json_mode,
        json_mode,
    ]


def test_gateway_needs_at_least_one_provider():
    with pytest.raises(ValueError):
        AIGateway([])


# --------------------------------------------------------------------------
# No personal information in logs or errors
# --------------------------------------------------------------------------


def test_logs_and_errors_never_contain_personal_information(caplog):
    leaking_error = RuntimeError(" ".join(SENSITIVE_VALUES))
    ollama = ScriptedProvider("ollama", leaking_error)
    fallback = ScriptedProvider("openai-compatible", leaking_error)

    with caplog.at_level("DEBUG"), pytest.raises(AIGatewayError) as error:
        make_gateway(ollama, fallback).complete(
            system_prompt="system", payload=PAYLOAD, masker=masker()
        )

    logged = " ".join(str(vars(record)) for record in caplog.records)
    for value in SENSITIVE_VALUES:
        assert value not in logged
        assert value not in str(error.value)
    reasons = [getattr(record, "reason", None) for record in caplog.records]
    assert reasons.count("unexpected_error") == 2


def test_success_logs_show_provider_and_masking_but_no_content(caplog):
    ollama = ScriptedProvider("ollama", "reply mentioning [NAME_x_1]")

    with caplog.at_level("INFO"):
        make_gateway(ollama).complete(
            system_prompt="system", payload=PAYLOAD, masker=masker()
        )

    records = [r for r in caplog.records if r.name == "app.services.ai_gateway"]
    sent = next(r for r in records if r.getMessage() == "AI gateway request sent")
    assert sent.provider == "ollama"
    assert sent.masked is True
    assert "AI gateway request completed" in caplog.text
    assert "reply mentioning" not in caplog.text
    assert "Call" not in caplog.text


# --------------------------------------------------------------------------
# HTTP providers
# --------------------------------------------------------------------------


class FakeResponse:
    def __init__(self, payload=None, status_code=200, invalid_json=False):
        self.payload = payload
        self.status_code = status_code
        self.invalid_json = invalid_json

    def raise_for_status(self):
        if self.status_code >= 400:
            request = httpx.Request("POST", "http://ai.test")
            raise httpx.HTTPStatusError(
                "failed",
                request=request,
                response=httpx.Response(self.status_code, request=request),
            )

    def json(self):
        if self.invalid_json:
            raise json.JSONDecodeError("bad", "doc", 0)
        return self.payload


def capture_post(monkeypatch, response):
    calls = []

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr(ai_gateway.httpx, "post", fake_post)
    return calls


MESSAGES = [{"role": "user", "content": "hi"}]


def test_ollama_provider_uses_native_chat_api(monkeypatch):
    calls = capture_post(
        monkeypatch, FakeResponse({"message": {"content": "hello from ollama"}})
    )

    reply = OllamaProvider("http://ollama:11434/", "llama3.2").complete(MESSAGES, 7)

    assert reply == "hello from ollama"
    url, kwargs = calls[0]
    assert url == "http://ollama:11434/api/chat"
    assert kwargs["json"]["model"] == "llama3.2"
    assert kwargs["json"]["stream"] is False
    assert kwargs["json"]["messages"] == MESSAGES
    assert kwargs["timeout"] == 7


def test_ollama_provider_requests_json_only_in_json_mode(monkeypatch):
    calls = capture_post(monkeypatch, FakeResponse({"message": {"content": "{}"}}))
    provider = OllamaProvider("http://ollama:11434", "llama3.2")

    provider.complete(MESSAGES, 3)
    provider.complete(MESSAGES, 3, json_mode=True)

    assert "format" not in calls[0][1]["json"]
    assert calls[1][1]["json"]["format"] == "json"


def test_openai_compatible_provider_requests_json_only_in_json_mode(monkeypatch):
    calls = capture_post(
        monkeypatch, FakeResponse({"choices": [{"message": {"content": "{}"}}]})
    )
    provider = OpenAICompatibleProvider("http://ai.test/v1", "gpt-x")

    provider.complete(MESSAGES, 3)
    provider.complete(MESSAGES, 3, json_mode=True)

    assert "response_format" not in calls[0][1]["json"]
    assert calls[1][1]["json"]["response_format"] == {"type": "json_object"}


def test_openai_compatible_provider_sends_bearer_key(monkeypatch):
    calls = capture_post(
        monkeypatch, FakeResponse({"choices": [{"message": {"content": "hello"}}]})
    )

    reply = OpenAICompatibleProvider("http://ai.test/v1/", "gpt-x", "key-1").complete(
        MESSAGES, 3
    )

    assert reply == "hello"
    url, kwargs = calls[0]
    assert url == "http://ai.test/v1/chat/completions"
    assert kwargs["headers"]["Authorization"] == "Bearer key-1"
    assert kwargs["json"]["model"] == "gpt-x"


def test_openai_compatible_provider_omits_authorization_without_key(monkeypatch):
    calls = capture_post(
        monkeypatch, FakeResponse({"choices": [{"message": {"content": "hi"}}]})
    )

    OpenAICompatibleProvider("http://ai.test/v1", "gpt-x").complete(MESSAGES, 3)

    assert "Authorization" not in calls[0][1]["headers"]


@pytest.mark.parametrize(
    ("response", "reason", "retryable"),
    [
        (httpx.ReadTimeout("slow"), "timeout", True),
        (httpx.ConnectError("refused"), "connection", True),
        (FakeResponse(status_code=503), "http_503", True),
        (FakeResponse(status_code=429), "http_429", True),
        (FakeResponse(status_code=400), "http_400", False),
        (FakeResponse(invalid_json=True), "invalid_response", False),
        (FakeResponse({"unexpected": "shape"}), "invalid_response", False),
    ],
)
@pytest.mark.parametrize(
    "provider",
    [
        OllamaProvider("http://ollama:11434", "llama3.2"),
        OpenAICompatibleProvider("http://ai.test/v1", "gpt-x"),
    ],
    ids=["ollama", "openai-compatible"],
)
def test_provider_errors_are_classified(
    monkeypatch, provider, response, reason, retryable
):
    capture_post(monkeypatch, response)

    with pytest.raises(ProviderError) as error:
        provider.complete(MESSAGES, 3)

    assert error.value.reason == reason
    assert error.value.retryable is retryable


# --------------------------------------------------------------------------
# Configuration from env (no code changes needed)
# --------------------------------------------------------------------------


def test_no_gateway_without_any_provider(gateway_env):
    assert build_ai_gateway() is None


def test_ollama_is_main_provider_and_openai_compatible_is_fallback(gateway_env):
    gateway_env.setenv("AI_OLLAMA_BASE_URL", "http://host.docker.internal:11434")
    gateway_env.setenv("AI_OLLAMA_MODEL", "llama3.2")
    gateway_env.setenv("AI_FALLBACK_BASE_URL", "https://api.example.com/v1")
    gateway_env.setenv("AI_FALLBACK_MODEL", "gpt-x")
    gateway_env.setenv("AI_FALLBACK_API_KEY", "secret")

    gateway = build_ai_gateway()

    ollama, fallback = gateway.providers
    assert isinstance(ollama, OllamaProvider)
    assert ollama.model == "llama3.2"
    assert isinstance(fallback, OpenAICompatibleProvider)
    assert fallback.model == "gpt-x"
    assert fallback.api_key == "secret"


def test_model_and_timeout_changes_take_effect_from_env(gateway_env):
    gateway_env.setenv("AI_OLLAMA_BASE_URL", "http://ollama:11434")
    gateway_env.setenv("AI_OLLAMA_MODEL", "llama3.2")
    gateway_env.setenv("AI_TIMEOUT_SECONDS", "30")
    first = build_ai_gateway()

    gateway_env.setenv("AI_OLLAMA_MODEL", "qwen2.5:7b")
    gateway_env.setenv("AI_TIMEOUT_SECONDS", "0.5")
    second = build_ai_gateway()

    assert (first.providers[0].model, first.timeout) == ("llama3.2", 30.0)
    assert (second.providers[0].model, second.timeout) == ("qwen2.5:7b", 0.5)


def test_legacy_ai_base_url_still_configures_the_fallback(gateway_env):
    gateway_env.setenv("AI_BASE_URL", "http://localhost:11434/v1")
    gateway_env.setenv("AI_MODEL", "llama3.2")
    gateway_env.setenv("AI_API_KEY", "old-key")

    (provider,) = build_ai_gateway().providers

    assert isinstance(provider, OpenAICompatibleProvider)
    assert provider.base_url == "http://localhost:11434/v1"
    assert provider.api_key == "old-key"


def test_new_fallback_variables_win_over_legacy_names(gateway_env):
    gateway_env.setenv("AI_BASE_URL", "http://old/v1")
    gateway_env.setenv("AI_MODEL", "old-model")
    gateway_env.setenv("AI_FALLBACK_BASE_URL", "http://new/v1")
    gateway_env.setenv("AI_FALLBACK_MODEL", "new-model")

    (provider,) = build_ai_gateway().providers

    assert (provider.base_url, provider.model) == ("http://new/v1", "new-model")


def test_legacy_api_key_is_never_sent_to_the_new_fallback_url(gateway_env):
    gateway_env.setenv("AI_API_KEY", "legacy-key")
    gateway_env.setenv("AI_FALLBACK_BASE_URL", "https://new-provider.example/v1")
    gateway_env.setenv("AI_FALLBACK_MODEL", "new-model")

    (provider,) = build_ai_gateway().providers

    assert provider.base_url == "https://new-provider.example/v1"
    assert provider.api_key == ""


def test_new_fallback_api_key_is_never_sent_to_the_legacy_url(gateway_env):
    gateway_env.setenv("AI_BASE_URL", "http://old/v1")
    gateway_env.setenv("AI_MODEL", "old-model")
    gateway_env.setenv("AI_FALLBACK_API_KEY", "new-key")

    assert build_ai_gateway() is None


def test_partial_new_fallback_group_does_not_borrow_legacy_values(gateway_env, caplog):
    gateway_env.setenv("AI_BASE_URL", "http://old/v1")
    gateway_env.setenv("AI_MODEL", "old-model")
    gateway_env.setenv("AI_API_KEY", "legacy-key")
    gateway_env.setenv("AI_FALLBACK_MODEL", "new-model")
    gateway_env.setenv("AI_OLLAMA_BASE_URL", "http://ollama:11434")
    gateway_env.setenv("AI_OLLAMA_MODEL", "llama3.2")

    with caplog.at_level("WARNING"):
        gateway = build_ai_gateway()

    assert [provider.name for provider in gateway.providers] == ["ollama"]
    assert "fallback provider is disabled" in caplog.text


@pytest.mark.parametrize("value", ["abc", "", "0", "-3", "nan", "inf"])
def test_invalid_timeout_falls_back_to_default(gateway_env, value):
    gateway_env.setenv("AI_OLLAMA_BASE_URL", "http://ollama:11434")
    gateway_env.setenv("AI_OLLAMA_MODEL", "llama3.2")
    gateway_env.setenv("AI_TIMEOUT_SECONDS", value)

    assert build_ai_gateway().timeout == ai_gateway.DEFAULT_TIMEOUT_SECONDS


@pytest.mark.parametrize(
    ("value", "expected"),
    [("", 1), ("0", 0), ("2", 2), ("99", 3), ("-1", 0), ("two", 1)],
)
def test_max_retries_from_env(gateway_env, value, expected):
    gateway_env.setenv("AI_OLLAMA_BASE_URL", "http://ollama:11434")
    gateway_env.setenv("AI_OLLAMA_MODEL", "llama3.2")
    gateway_env.setenv("AI_MAX_RETRIES", value)

    assert build_ai_gateway().max_retries == expected


# --------------------------------------------------------------------------
# No AI model is called outside the gateway
# --------------------------------------------------------------------------

APP_DIR = Path(__file__).resolve().parents[1] / "app"
GATEWAY_FILE = APP_DIR / "services" / "ai_gateway.py"
DIRECT_MODEL_CALL = re.compile(
    r"/chat/completions|/api/chat|/api/generate|/v1/completions"
    r"|^\s*(?:import|from)\s+(?:openai|ollama|anthropic|litellm)\b",
    re.MULTILINE,
)


def test_no_direct_model_calls_outside_gateway():
    offenders = [
        str(path.relative_to(APP_DIR))
        for path in APP_DIR.rglob("*.py")
        if path != GATEWAY_FILE and DIRECT_MODEL_CALL.search(path.read_text())
    ]

    assert offenders == [], f"AI models must only be called via ai_gateway: {offenders}"
