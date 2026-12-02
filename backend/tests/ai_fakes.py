# Substantial AI assistance used; verified with backend unit tests.
# 50% or more AI-generated code
"""Test helpers for code that calls AI models through the gateway."""

import json

from app.services.ai_gateway import AIGateway


class SuggesterProvider:
    """A fake ChatProvider that hands the decoded items to ``suggester.suggest``.

    Lets tests describe the model's behaviour as plain Python while every
    request still goes through the real gateway (masking, PII check, errors).
    """

    name = "fake"
    model = "fake-model"

    def __init__(self, suggester) -> None:
        self.suggester = suggester
        self.sent_messages: list[list[dict]] = []

    def complete(
        self, messages: list[dict], timeout: float, json_mode: bool = False
    ) -> str:
        self.sent_messages.append(messages)
        self.json_mode = json_mode
        items = json.loads(messages[1]["content"])
        return json.dumps({"suggestions": self.suggester.suggest(items)})


def gateway_for(suggester) -> AIGateway:
    return AIGateway(
        [SuggesterProvider(suggester)],
        max_retries=0,
        sleep=lambda _seconds: None,
    )
