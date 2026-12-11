# Substantial AI assistance used;
"""CI masking test: fixed synthetic clients, read back from the database.

Seeds the synthetic data inside a rolled-back transaction, loads the
clients from scripts.synthetic.fixtures by their fixed ids, and checks that
masking removes every known PII value.

Two masking paths are covered:
- mask_for_ai(): replaces client fields with deterministic tokens before
  data is sent to the AI.
- redact_data(): regex redaction of emails, phones and SINs in any value.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.security.anonymizer import TokenStore, mask_for_ai
from app.core.security.redactor import REDACTED, redact_data
from scripts.synthetic.fixtures import (
    CLIENT_FIXTURES,
    CLIENT_PII_FIELDS,
    ClientFixture,
)
from scripts.synthetic.generator import generate
from scripts.synthetic.writer import (
    configure_transaction_context,
    insert_synthetic_rows,
)

SEED = 42
# Same 32-byte test secret as tests/security/test_anonymizer.py.
TEST_SECRET = b"test-secret-for-anonymization-32"

FIXED_BY_ID: dict[Any, ClientFixture] = {
    client.id: client for client in CLIENT_FIXTURES
}


@asynccontextmanager
async def rolled_back_transaction(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """Yield a session inside a transaction that is always rolled back."""
    async with session_factory() as session:
        await session.begin()
        try:
            yield session
        finally:
            await session.rollback()


async def seed_and_load_fixed_clients(session: AsyncSession) -> list[dict[str, Any]]:
    """Seed synthetic data, then read the fixed clients back from the DB."""
    await configure_transaction_context(session)
    await insert_synthetic_rows(session, generate(SEED))

    rows = (
        (
            await session.execute(
                text("SELECT * FROM clients WHERE id = ANY(:ids) ORDER BY id"),
                {"ids": list(FIXED_BY_ID)},
            )
        )
        .mappings()
        .all()
    )
    return [dict(row) for row in rows]


def known_pii(client: ClientFixture) -> list[str]:
    return [getattr(client, field) for field in CLIENT_PII_FIELDS]


def to_masking_input(row: dict[str, Any]) -> dict[str, Any]:
    """Map a new-schema clients row to the fields mask_for_ai() expects.

    mask_for_ai() still uses the legacy v1 field names (name, phone_number).
    It copies its input and only overwrites those names, so passing a raw
    new-schema row would leave display_name and phone unmasked
    (see test_mask_for_ai_on_raw_new_schema_row below).

    date_of_birth is deliberately not sent: mask_for_ai() does not mask it.
    """
    return {
        "id": row["id"],
        "name": row["display_name"],
        "email": row["email"],
        "phone_number": row["phone"],
        "address": row["address"],
        "occupation": row["occupation"],
        "onboarding_stage": row["onboarding_stage"],
    }


async def test_fixed_clients_are_seeded_with_known_values(session_factory):
    async with rolled_back_transaction(session_factory) as session:
        rows = await seed_and_load_fixed_clients(session)

    assert len(rows) == len(CLIENT_FIXTURES)
    for row in rows:
        client = FIXED_BY_ID[row["id"]]
        assert row["display_name"] == client.display_name
        assert row["email"] == client.email
        assert row["phone"] == client.phone
        assert row["address"] == client.address
        assert row["occupation"] == client.occupation
        assert row["date_of_birth"] == client.date_of_birth
        assert row["onboarding_stage"] == client.onboarding_stage.value


async def test_mask_for_ai_removes_all_known_pii(session_factory):
    async with rolled_back_transaction(session_factory) as session:
        rows = await seed_and_load_fixed_clients(session)

    store = TokenStore(secret=TEST_SECRET)
    for row in rows:
        client = FIXED_BY_ID[row["id"]]
        masked = mask_for_ai(to_masking_input(row), store)

        for value in known_pii(client):
            assert value not in repr(masked), f"{value!r} survived masking"

        # Non-PII fields are kept so the AI still has useful context.
        assert masked["id"] == row["id"]
        assert masked["onboarding_stage"] == client.onboarding_stage.value


async def test_mask_for_ai_gives_each_fixed_client_distinct_tokens(session_factory):
    async with rolled_back_transaction(session_factory) as session:
        rows = await seed_and_load_fixed_clients(session)

    store = TokenStore(secret=TEST_SECRET)
    masked = [mask_for_ai(to_masking_input(row), store) for row in rows]

    for field in ("name", "email", "phone_number", "address", "occupation"):
        values = [item[field] for item in masked]
        assert len(set(values)) == len(values), f"duplicate masked {field}"


async def test_redact_data_removes_known_emails_and_phones(session_factory):
    async with rolled_back_transaction(session_factory) as session:
        rows = await seed_and_load_fixed_clients(session)

    for row in rows:
        client = FIXED_BY_ID[row["id"]]
        redacted = redact_data(row)

        assert redacted["email"] == REDACTED
        assert redacted["phone"] == REDACTED
        assert client.email not in repr(redacted)
        assert client.phone not in repr(redacted)
        # The regex redactor only handles emails, phones and SINs; names and
        # addresses are protected by mask_for_ai(), not by redaction.
        assert redacted["display_name"] == client.display_name


async def test_mask_for_ai_on_raw_new_schema_row(session_factory):
    async with rolled_back_transaction(session_factory) as session:
        rows = await seed_and_load_fixed_clients(session)

    store = TokenStore(secret=TEST_SECRET)
    for row in rows:
        client = FIXED_BY_ID[row["id"]]
        masked = mask_for_ai(row, store)

        assert client.display_name not in repr(masked)
        assert client.phone not in repr(masked)
