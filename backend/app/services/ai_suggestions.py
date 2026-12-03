# 50% or more AI-generated code ;  verified with backend unit tests.
# The business logic was designed and
# implemented by me with AI assistance. All AI-generated code was
# manually reviewed, adapted, and tested to ensure correctness.
"""Optional AI suggestions for the advisor's priority actions.

AI is strictly best-effort: if it is disabled, misconfigured, slow, or returns
something unusable, callers get a status of "disabled" or "unavailable" and an
empty list. It never raises, so the dashboard keeps working without it.

All model calls go through ``app.services.ai_gateway``; this module only builds
the prompt, picks a masking context per follow-up and restores the reply.
"""

import json
import os
from typing import Any

from app.core.security.anonymizer import MaskingContext
from app.observability.logging_config import get_logger
from app.services.ai_gateway import AIGateway, build_ai_gateway

logger = get_logger("app.services.ai_suggestions")

MAX_ITEMS_SENT = 10
MAX_SUGGESTIONS = 5
MAX_SUGGESTION_LENGTH = 300

SYSTEM_PROMPT = (
    "You help a financial advisor decide what to do next. You receive a JSON "
    "list of urgent follow-ups. For the most important ones, write one short, "
    "concrete next step each (max 25 words). Do not invent facts that are not "
    'in the input. Reply with JSON only, in the form {"suggestions": '
    '[{"follow_up_id": "<uuid>", "text": "<next step>"}]}.'
    " Preserve any personal-information placeholders exactly as "
    "provided. Do not modify or invent placeholders."
)


class PerItemMasker:
    """Masks item ``i`` of a list with its own context.
    Each follow-up gets its own placeholder namespace, so the model cannot
    move one client's details into another follow-up's suggestion.
    """

    def __init__(self, contexts: list[MaskingContext]) -> None:
        self.contexts = contexts

    def mask(self, value: Any) -> Any:
        if not isinstance(value, list) or len(value) != len(self.contexts):
            raise ValueError("PerItemMasker expects one item per context.")
        return [
            {k: v if k == "follow_up_id" else context.mask(v) for k, v in item.items()}
            for context, item in zip(self.contexts, value, strict=True)
        ]

    def contains_pii(self, text: str) -> bool:
        """Check for PII known to any follow-up context."""
        return any(context.contains_pii(text) for context in self.contexts)


def ai_suggestions_enabled() -> bool:
    return os.getenv("AI_SUGGESTIONS_ENABLED", "false").lower() in {
        "1",
        "true",
        "yes",
    }


def get_ai_gateway() -> AIGateway | None:
    """The configured gateway, or None if AI suggestions are turned off."""
    if not ai_suggestions_enabled():
        return None
    gateway = build_ai_gateway()
    if gateway is None:
        logger.warning("AI suggestions enabled but no AI provider is configured")
    return gateway


def _parse_suggestions(content: str) -> list[dict]:
    """Read the suggestions from the model's reply.

    Expects ``{"suggestions": [...]}`` but also accepts what small models
    often return instead: the JSON wrapped in prose or code fences, a bare
    list of suggestions, or a single suggestion object.
    """
    starts = [index for index in (content.find("{"), content.find("[")) if index != -1]
    if not starts:
        raise ValueError("AI response did not contain JSON.")
    parsed, _ = json.JSONDecoder().raw_decode(content[min(starts) :])

    if isinstance(parsed, list):
        return parsed
    if not isinstance(parsed, dict):
        raise TypeError("AI response is not a JSON object or list.")
    if "suggestions" not in parsed:
        return [parsed] if "follow_up_id" in parsed else []
    suggestions = parsed["suggestions"]
    if not isinstance(suggestions, list):
        raise TypeError("AI response 'suggestions' is not a list.")
    return suggestions


def _to_prompt_item(action: dict) -> dict:
    # Deliberately excludes client name, email, phone and other identifiers.
    return {
        "follow_up_id": action["follow_up_id"],
        "reason": action["reason"],
        "financial_planning_stage": action.get("financial_planning_stage"),
        "priority": action["priority"],
        "urgency": action["urgency_reason"],
    }


def get_suggestions(actions: list[dict], gateway: AIGateway | None) -> dict:
    """Return privacy-protected AI suggestions."""

    if gateway is None:
        return {"status": "disabled", "suggestions": []}
    if not actions:
        return {"status": "available", "suggestions": []}
    try:
        selected = actions[:MAX_ITEMS_SENT]
        clients = [
            {
                "name": action.get("client_name"),
                "email": action.get("client_email"),
                "phone_number": action.get("client_phone_number"),
                "address": action.get("client_address"),
                "occupation": action.get("client_occupation"),
                "date_of_birth": action.get("client_date_of_birth"),
            }
            for action in actions
        ]

        contexts = [MaskingContext(clients) for _ in selected]
        context_by_id = {
            action["follow_up_id"]: context
            for action, context in zip(selected, contexts, strict=True)
        }

        content = gateway.complete(
            system_prompt=SYSTEM_PROMPT,
            payload=[_to_prompt_item(action) for action in selected],
            masker=PerItemMasker(contexts),
            json_mode=True,
        )
        raw_suggestions = _parse_suggestions(content)

        suggestions = []
        for suggestion in raw_suggestions:
            if not isinstance(suggestion, dict):
                continue
            follow_up_id = suggestion.get("follow_up_id")
            text = suggestion.get("text")
            if (
                isinstance(follow_up_id, bool)
                or not isinstance(follow_up_id, (int, str))
                or follow_up_id not in context_by_id
                or not isinstance(text, str)
            ):
                continue
            text = text.strip()
            if not text:
                continue

            context = context_by_id[follow_up_id]

            if context.has_unknown_placeholders(text):
                continue
            text = context.restore(text)
            suggestions.append(
                {
                    "follow_up_id": follow_up_id,
                    "text": text[:MAX_SUGGESTION_LENGTH],
                }
            )
            if len(suggestions) == MAX_SUGGESTIONS:
                break
        return {
            "status": "available",
            "suggestions": suggestions,
        }
    except Exception:  # noqa: BLE001
        # Fail closed without logging potentially sensitive exception details.
        logger.warning("AI suggestions unavailable")
        return {
            "status": "unavailable",
            "suggestions": [],
        }
