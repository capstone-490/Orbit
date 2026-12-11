# Substantial AI assistance used.

from app.core.security.anonymizer import MaskingContext
from app.services.ai_gateway import AIGateway, OllamaProvider
from scripts.synthetic.fixtures import CLIENT_FIXTURES
from tests.fixtures.ai_privacy import to_privacy_client
from tests.integration.test_synthetic_masking_db import (
    rolled_back_transaction,
    seed_and_load_fixed_clients,
)
from tests.security.privacy_assertions import assert_no_pii


async def test_seeded_client_pii_never_reaches_ai_provider(
    session_factory,
    captured_ai_requests,
):
    async with rolled_back_transaction(session_factory) as session:
        rows = await seed_and_load_fixed_clients(session)

    assert len(rows) == len(CLIENT_FIXTURES)

    clients = [to_privacy_client(row) for row in rows]

    gateway = AIGateway(
        [
            OllamaProvider(
                base_url="http://ai.test",
                model="test-model",
            )
        ],
        max_retries=0,
        sleep=lambda _seconds: None,
    )

    payload = [
        {
            "reason": (
                f"Contact {client['name']} at "
                f"{client['email']} or "
                f"{client['phone_number']}. "
                f"Address: {client['address']}. "
                f"Occupation: {client['occupation']}."
            )
        }
        for client in clients
    ]

    result = gateway.complete(
        system_prompt="Suggest a follow-up action.",
        payload=payload,
        masker=MaskingContext(clients),
        json_mode=True,
    )

    assert result == '{"suggestions": []}'
    assert len(captured_ai_requests) == 1

    for request in captured_ai_requests:
        assert_no_pii(request, clients)
