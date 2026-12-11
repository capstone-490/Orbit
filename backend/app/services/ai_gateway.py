# Substantial AI assistance used; verified with backend unit tests.
# 50% or more AI-generated code
"""Single entry point for every AI model call in Orbit.

Every request to an AI model must go through ``AIGateway.complete``. The
gateway guarantees three things:

1. Masking is always applied. Callers must pass a masker; the payload is
   masked before it is serialized, and a final PII check on every message
   (system prompt and payload) refuses to send anything that still looks
   like an email, phone number or SIN. Client data belongs in the payload,
   never in the system prompt.
2. Providers are tried in order. Ollama is the main provider and an
   OpenAI-compatible API is the fallback. Transient failures (timeouts,
   connection errors, 429 and 5xx responses) are retried before moving on.
   Callers that need structured output pass ``json_mode=True`` and every
   provider is asked to return valid JSON.
3. Failures are clean. When every provider fails, the gateway raises
   ``AIGatewayError`` with a generic message. Logs record the provider,
   attempt and failure category only, never prompts, responses or
   exception messages, which may contain client data.

No other module may call an AI model directly (see
``tests/test_ai_gateway.py::test_no_direct_model_calls_outside_gateway``).
"""

import json
import math
import os
import time
from collections.abc import Callable, Sequence
from typing import Any, Protocol

import httpx

from app.core.security.patterns import PII_PATTERN
from app.observability.logging_config import get_logger

logger = get_logger("app.services.ai_gateway")

DEFAULT_TIMEOUT_SECONDS = 5.0
DEFAULT_MAX_RETRIES = 1
MAX_RETRIES_LIMIT = 3
RETRY_BACKOFF_SECONDS = 0.5
TEMPERATURE = 0.2


class AIGatewayError(Exception):
    """Raised when no provider could answer. The message never contains PII."""

    def __init__(self, message: str = "AI providers are unavailable.") -> None:
        super().__init__(message)


class ProviderError(Exception):
    """A provider call failed.

    ``reason`` is a short category (``timeout``, ``connection``, ``http_503``,
    ``invalid_response``...) that is safe to log.
    """

    def __init__(self, reason: str, *, retryable: bool) -> None:
        super().__init__(reason)
        self.reason = reason
        self.retryable = retryable


class Masker(Protocol):
    def mask(self, value: Any) -> Any: ...


class ChatProvider(Protocol):
    name: str
    model: str

    def complete(
        self, messages: list[dict], timeout: float, json_mode: bool = False
    ) -> str: ...


def _post_json(url: str, *, headers: dict, body: dict, timeout: float) -> Any:
    """POST and return the decoded JSON body, mapping failures to ProviderError."""
    try:
        response = httpx.post(url, headers=headers, json=body, timeout=timeout)
        response.raise_for_status()
        return response.json()
    except httpx.TimeoutException:
        raise ProviderError("timeout", retryable=True) from None
    except httpx.HTTPStatusError as error:
        status = error.response.status_code
        retryable = status == 429 or status >= 500
        raise ProviderError(f"http_{status}", retryable=retryable) from None
    except httpx.TransportError:
        raise ProviderError("connection", retryable=True) from None
    except ValueError:
        raise ProviderError("invalid_response", retryable=False) from None


class OllamaProvider:
    """Ollama's native chat API (``POST {base_url}/api/chat``)."""

    name = "ollama"

    def __init__(self, base_url: str, model: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model

    def complete(
        self, messages: list[dict], timeout: float, json_mode: bool = False
    ) -> str:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": TEMPERATURE},
        }
        if json_mode:
            # Ollama constrains generation so the reply is always valid JSON.
            body["format"] = "json"
        data = _post_json(
            f"{self.base_url}/api/chat",
            headers={"Content-Type": "application/json"},
            body=body,
            timeout=timeout,
        )
        try:
            content = data["message"]["content"]
        except KeyError, TypeError:
            raise ProviderError("invalid_response", retryable=False) from None
        if not isinstance(content, str):
            raise ProviderError("invalid_response", retryable=False)
        return content


class OpenAICompatibleProvider:
    """Any OpenAI-compatible chat API (``POST {base_url}/chat/completions``)."""

    name = "openai-compatible"

    def __init__(self, base_url: str, model: str, api_key: str = "") -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key

    def complete(
        self, messages: list[dict], timeout: float, json_mode: bool = False
    ) -> str:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        body: dict[str, Any] = {
            "model": self.model,
            "temperature": TEMPERATURE,
            "messages": messages,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        data = _post_json(
            f"{self.base_url}/chat/completions",
            headers=headers,
            body=body,
            timeout=timeout,
        )
        try:
            content = data["choices"][0]["message"]["content"]
        except KeyError, IndexError, TypeError:
            raise ProviderError("invalid_response", retryable=False) from None
        if not isinstance(content, str):
            raise ProviderError("invalid_response", retryable=False)
        return content


class AIGateway:
    """Masks, sends, retries and falls back. The only way to reach a model."""

    def __init__(
        self,
        providers: Sequence[ChatProvider],
        *,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        max_retries: int = DEFAULT_MAX_RETRIES,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not providers:
            raise ValueError("AIGateway needs at least one provider.")
        self.providers = list(providers)
        self.timeout = timeout
        self.max_retries = max_retries
        self._sleep = sleep

    def complete(
        self,
        *,
        system_prompt: str,
        payload: Any,
        masker: Masker,
        json_mode: bool = False,
    ) -> str:
        """Mask ``payload``, send it with ``system_prompt`` and return the reply.

        The reply still contains placeholders; the caller restores them with
        the same masker. With ``json_mode`` the providers are asked to return
        valid JSON. Raises ``AIGatewayError`` if nothing could answer.
        """
        if masker is None:
            raise AIGatewayError("Refusing to send an unmasked AI request.")

        contains_pii = getattr(masker, "contains_pii", None)

        if callable(contains_pii) and contains_pii(system_prompt):
            logger.warning(
                "AI request blocked: unmasked personal data detected",
                extra={"role": "system"},
            )
            raise AIGatewayError("Refusing to send an unmasked AI request.")

        user_content = json.dumps(masker.mask(payload))

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]

        # Backstop on every message that leaves Orbit, not only the payload.
        for message in messages:
            if PII_PATTERN.search(message["content"]):
                logger.warning(
                    "AI request blocked: unmasked personal data detected",
                    extra={"role": message["role"]},
                )
                raise AIGatewayError("Refusing to send an unmasked AI request.")

        for index, provider in enumerate(self.providers):
            if index > 0:
                logger.warning(
                    "AI gateway falling back to next provider",
                    extra={"provider": provider.name},
                )
            content = self._try_provider(provider, messages, json_mode)
            if content is not None:
                return content

        logger.warning("AI gateway: all providers failed")
        raise AIGatewayError()

    def _try_provider(
        self, provider: ChatProvider, messages: list[dict], json_mode: bool
    ) -> str | None:
        attempts = self.max_retries + 1
        for attempt in range(1, attempts + 1):
            started = time.perf_counter()
            logger.info(
                "AI gateway request sent",
                extra={
                    "provider": provider.name,
                    "model": provider.model,
                    "attempt": attempt,
                    "masked": True,
                },
            )
            try:
                content = provider.complete(messages, self.timeout, json_mode)
            except ProviderError as error:
                reason, retryable = error.reason, error.retryable
            except Exception:  # noqa: BLE001
                # Unknown failures are not retried; the message may hold PII.
                reason, retryable = "unexpected_error", False
            else:
                logger.info(
                    "AI gateway request completed",
                    extra={
                        "provider": provider.name,
                        "model": provider.model,
                        "attempt": attempt,
                        "duration_ms": round((time.perf_counter() - started) * 1000),
                    },
                )
                return content

            logger.warning(
                "AI gateway provider attempt failed",
                extra={
                    "provider": provider.name,
                    "attempt": attempt,
                    "reason": reason,
                },
            )
            if not retryable or attempt == attempts:
                return None
            self._sleep(RETRY_BACKOFF_SECONDS * attempt)
        return None


# --------------------------------------------------------------------------
# Configuration from environment variables
# --------------------------------------------------------------------------


def _env(name: str) -> str:
    return os.getenv(name, "").strip()


def timeout_from_env() -> float:
    """AI_TIMEOUT_SECONDS, falling back to the default if it is invalid."""
    raw = _env("AI_TIMEOUT_SECONDS")
    if not raw:
        return DEFAULT_TIMEOUT_SECONDS
    try:
        timeout = float(raw)
    except ValueError:
        logger.warning("AI_TIMEOUT_SECONDS is not a number; using the default")
        return DEFAULT_TIMEOUT_SECONDS
    if not math.isfinite(timeout) or timeout <= 0:
        logger.warning(
            "AI_TIMEOUT_SECONDS must be a positive number; using the default"
        )
        return DEFAULT_TIMEOUT_SECONDS
    return timeout


def max_retries_from_env() -> int:
    """AI_MAX_RETRIES (0 to 3), falling back to the default if it is invalid."""
    raw = _env("AI_MAX_RETRIES")
    if not raw:
        return DEFAULT_MAX_RETRIES
    try:
        retries = int(raw)
    except ValueError:
        logger.warning("AI_MAX_RETRIES is not a whole number; using the default")
        return DEFAULT_MAX_RETRIES
    return min(max(retries, 0), MAX_RETRIES_LIMIT)


def _fallback_settings() -> tuple[str, str, str]:
    """URL, model and key of the fallback, all read from ONE group.

    If any AI_FALLBACK_* variable is set, only that group is used. Otherwise
    the older AI_BASE_URL / AI_MODEL / AI_API_KEY group is used, so existing
    .env files keep working. The groups are never mixed, so a key configured
    for one server is never sent to another.
    """
    url = _env("AI_FALLBACK_BASE_URL")
    model = _env("AI_FALLBACK_MODEL")
    key = _env("AI_FALLBACK_API_KEY")
    if url or model or key:
        if not (url and model):
            logger.warning(
                "AI_FALLBACK_BASE_URL and AI_FALLBACK_MODEL must both be set; "
                "the fallback provider is disabled"
            )
        return url, model, key
    return _env("AI_BASE_URL"), _env("AI_MODEL"), _env("AI_API_KEY")


def providers_from_env() -> list[ChatProvider]:
    """Ollama first (if configured), then the OpenAI-compatible fallback."""
    providers: list[ChatProvider] = []

    ollama_url, ollama_model = _env("AI_OLLAMA_BASE_URL"), _env("AI_OLLAMA_MODEL")
    if ollama_url and ollama_model:
        providers.append(OllamaProvider(ollama_url, ollama_model))

    fallback_url, fallback_model, fallback_key = _fallback_settings()
    if fallback_url and fallback_model:
        providers.append(
            OpenAICompatibleProvider(fallback_url, fallback_model, fallback_key)
        )

    return providers


def build_ai_gateway() -> AIGateway | None:
    """Build the gateway from env vars, or None if no provider is configured."""
    providers = providers_from_env()
    if not providers:
        return None
    return AIGateway(
        providers,
        timeout=timeout_from_env(),
        max_retries=max_retries_from_env(),
    )
