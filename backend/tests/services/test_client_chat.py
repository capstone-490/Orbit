# 50% or more AI-generated code
import json
from unittest.mock import MagicMock

import pytest

from app.domain.exceptions import ClientNotFoundError
from app.services.ai_gateway import AIGateway, ProviderError
from app.services.client_chat import FALLBACK, ClientChatService
from app.services.clients import ClientService
from app.services.notes import NoteService
from tests.services.test_notes import (
    CLIENT_ID,
    MEM_ID,
    ORG_ID,
    OTHER_MEM_ID,
    PRINCIPAL,
    SUB_ID,
    make_client,
    make_note,
)
from tests.services.test_notes import (
    mock_uow as mock_uow,  # noqa: PLC0414
)


def make_service(uow: MagicMock, gateway: AIGateway | None) -> ClientChatService:
    return ClientChatService(ClientService(uow), NoteService(uow), gateway)


@pytest.mark.asyncio
async def test_chat_masks_question_and_notes_and_restores_answer(mock_uow):
    mock_uow.clients.get_by_id.return_value = make_client(email="alice@example.com")
    mock_uow.notes.list_by_client.return_value = [
        make_note(content="Alice Client plans to retire. Email alice@example.com.")
    ]
    provider = MagicMock()

    def complete(messages, timeout, json_mode=False):
        raw = messages[1]["content"]
        assert "Alice Client" not in raw
        assert "alice@example.com" not in raw
        payload = json.loads(raw)
        assert "plans to retire" in payload["notes"][0]["content"]
        assert "alice@example.com" not in payload["question"]
        return f"{payload['client']['name']} plans to retire."

    provider.complete.side_effect = complete
    service = make_service(mock_uow, AIGateway([provider], max_retries=0))
    answer = await service.answer(
        PRINCIPAL, client_id=CLIENT_ID, question="Plans for alice@example.com?"
    )
    assert answer == "Alice Client plans to retire."
    mock_uow.notes.list_by_client.assert_awaited_once_with(
        ORG_ID, SUB_ID, CLIENT_ID, advisor_membership_id=MEM_ID, limit=50, offset=0
    )
    provider.complete.assert_called_once()


@pytest.mark.asyncio
async def test_chat_denies_other_advisor_before_model_call(mock_uow):
    mock_uow.clients.get_by_id.return_value = make_client(
        primary_advisor_membership_id=OTHER_MEM_ID
    )
    provider = MagicMock()
    service = make_service(mock_uow, AIGateway([provider]))
    with pytest.raises(ClientNotFoundError):
        await service.answer(PRINCIPAL, client_id=CLIENT_ID, question="Any notes?")
    provider.complete.assert_not_called()
    mock_uow.notes.list_by_client.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("reply", [None, "", "[NAME_unknown_1]"])
async def test_chat_fallback(mock_uow, reply):
    provider = MagicMock()
    if reply is None:
        provider.complete.side_effect = ProviderError("connection", retryable=True)
    else:
        provider.complete.return_value = reply
    service = make_service(mock_uow, AIGateway([provider], max_retries=0))
    assert (
        await service.answer(PRINCIPAL, client_id=CLIENT_ID, question="Any notes?")
        == FALLBACK
    )


@pytest.mark.asyncio
async def test_chat_without_provider(mock_uow):
    service = make_service(mock_uow, None)
    assert (
        await service.answer(PRINCIPAL, client_id=CLIENT_ID, question="Any notes?")
        == FALLBACK
    )


def test_chat_request_validation():
    from pydantic import ValidationError

    from app.api.v2.schemas.clients import ClientChatRequest

    assert ClientChatRequest(question="  Hello  ").question == "Hello"
    for question in ("", "   ", "x" * 2001):
        with pytest.raises(ValidationError):
            ClientChatRequest(question=question)
