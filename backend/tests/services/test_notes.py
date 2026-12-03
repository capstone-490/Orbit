from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import pytest

from app.dependencies.authentication import AuthPrincipal
from app.domain.entities import Client, Note
from app.domain.enums import ClientStatus
from app.domain.exceptions import (
    ClientNotFoundError,
    NoteNotFoundError,
    ValidationDomainError,
)
from app.services.notes import NoteService

ORG_ID = UUID("11111111-1111-4111-8111-111111111111")
SUB_ID = UUID("22222222-2222-4222-8222-222222222222")
CLIENT_ID = UUID("33333333-3333-4333-8333-333333333333")
MEM_ID = UUID("44444444-4444-4444-8444-444444444444")
OTHER_MEM_ID = UUID("99999999-9999-4999-8999-999999999999")
AGENT_ID = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
NOTE_ID = UUID("77777777-7777-4777-8777-777777777777")
NOW = datetime(2026, 11, 25, 16, 0, tzinfo=UTC)

PRINCIPAL = AuthPrincipal(
    identity_id=UUID("55555555-5555-4555-8555-555555555555"),
    organization_id=ORG_ID,
    subscription_id=SUB_ID,
    membership_id=MEM_ID,
    email="advisor@example.com",
)


def make_client(**overrides: Any) -> Client:
    data: dict[str, Any] = {
        "id": CLIENT_ID,
        "organization_id": ORG_ID,
        "subscription_id": SUB_ID,
        "display_name": "Alice Client",
        "primary_advisor_membership_id": MEM_ID,
        "status": ClientStatus.ACTIVE,
    }
    data.update(overrides)
    return Client(**data)


def make_note(**overrides: Any) -> Note:
    data: dict[str, Any] = {
        "id": NOTE_ID,
        "organization_id": ORG_ID,
        "subscription_id": SUB_ID,
        "client_id": CLIENT_ID,
        "title": "KYC Summary",
        "content": "Moderate risk tolerance; retiring in 15 years.",
        "author_membership_id": MEM_ID,
        "author_agent_id": None,
    }
    data.update(overrides)
    return Note(**data)


@pytest.fixture
def mock_uow() -> MagicMock:
    uow = MagicMock()
    uow.__aenter__ = AsyncMock(return_value=uow)
    uow.__aexit__ = AsyncMock(return_value=None)
    uow.set_tenant_context = AsyncMock()
    uow.commit = AsyncMock()
    uow.clients = MagicMock(get_by_id=AsyncMock(return_value=make_client()))
    uow.notes = MagicMock(
        get_by_id=AsyncMock(return_value=None),
        list_by_client=AsyncMock(return_value=[]),
        add=AsyncMock(),
        save=AsyncMock(),
        archive_version=AsyncMock(),
    )
    uow.outbox = MagicMock(
        enqueue_tuple_upserts=AsyncMock(),
        enqueue_tuple_revocations=AsyncMock(),
    )
    return uow


@pytest.fixture
def service(mock_uow: MagicMock) -> NoteService:
    return NoteService(mock_uow)


# --- Basic Cases ---


@pytest.mark.asyncio
async def test_list_and_get_note_scope_to_principal(
    service: NoteService,
    mock_uow: MagicMock,
):
    note = make_note()
    mock_uow.notes.list_by_client.return_value = [note]
    mock_uow.notes.get_by_id.return_value = (note, MEM_ID)

    listed = await service.list_client_notes(
        PRINCIPAL, client_id=CLIENT_ID, limit=10, offset=5
    )
    fetched = await service.get_note(PRINCIPAL, note_id=NOTE_ID)

    assert listed == [note]
    assert fetched is note
    mock_uow.notes.list_by_client.assert_awaited_once_with(
        ORG_ID, SUB_ID, CLIENT_ID, advisor_membership_id=MEM_ID, limit=10, offset=5
    )
    mock_uow.set_tenant_context.assert_awaited_with(
        ORG_ID, actor_id=MEM_ID, actor_type="membership"
    )
    mock_uow.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_note_persists_and_enqueues_authz_tuples(
    service: NoteService,
    mock_uow: MagicMock,
):
    created = await service.create_note(
        PRINCIPAL,
        client_id=CLIENT_ID,
        title="  Tax Review  ",
        content="  Maximize RRSP before March.  ",
    )

    assert created.title == "Tax Review"
    assert created.content == "Maximize RRSP before March."
    assert created.author_membership_id == MEM_ID
    mock_uow.notes.add.assert_awaited_once_with(created)

    enqueued_tuples = mock_uow.outbox.enqueue_tuple_upserts.await_args.kwargs["tuples"]
    assert {t.relation for t in enqueued_tuples} == {"client", "author_membership"}
    mock_uow.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_update_and_delete_note_preserve_unset_fields_and_revoke_tuples(
    service: NoteService,
    mock_uow: MagicMock,
):
    note = make_note()
    mock_uow.notes.get_by_id.return_value = (note, MEM_ID)

    updated = await service.update_note(
        PRINCIPAL, note_id=NOTE_ID, title="  Updated Title  ", now=NOW
    )
    assert updated.title == "Updated Title"
    assert updated.content == "Moderate risk tolerance; retiring in 15 years."
    assert updated.version == 2
    mock_uow.notes.archive_version.assert_awaited_once()
    mock_uow.notes.save.assert_awaited_with(note)

    await service.delete_note(PRINCIPAL, note_id=NOTE_ID, now=NOW)
    assert note.deleted_at == NOW
    mock_uow.outbox.enqueue_tuple_revocations.assert_awaited_once()
    assert mock_uow.commit.await_count == 2


# --- Edge Cases ---


@pytest.mark.asyncio
async def test_delete_agent_authored_note_only_revokes_client_tuple(
    service: NoteService,
    mock_uow: MagicMock,
):
    agent_note = make_note(author_membership_id=None, author_agent_id=AGENT_ID)
    mock_uow.notes.get_by_id.return_value = (agent_note, MEM_ID)

    await service.delete_note(PRINCIPAL, note_id=NOTE_ID, now=NOW)

    revoked = mock_uow.outbox.enqueue_tuple_revocations.await_args.kwargs["tuples"]
    assert [t.relation for t in revoked] == ["client"]
    mock_uow.commit.assert_awaited_once()


# --- Failure Cases ---


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "returned_lookup",
    [None, (make_note(), OTHER_MEM_ID)],
    ids=["missing", "other_advisor_client"],
)
async def test_inaccessible_note_raises_not_found_without_mutating(
    service: NoteService,
    mock_uow: MagicMock,
    returned_lookup: tuple[Note, UUID] | None,
):
    mock_uow.notes.get_by_id.return_value = returned_lookup

    with pytest.raises(NoteNotFoundError):
        await service.get_note(PRINCIPAL, note_id=NOTE_ID)
    with pytest.raises(NoteNotFoundError):
        await service.update_note(PRINCIPAL, note_id=NOTE_ID, title="Tampered")
    with pytest.raises(NoteNotFoundError):
        await service.delete_note(PRINCIPAL, note_id=NOTE_ID, now=NOW)

    mock_uow.notes.save.assert_not_awaited()
    mock_uow.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_client_scoped_note_ops_reject_inaccessible_client(
    service: NoteService,
    mock_uow: MagicMock,
):
    mock_uow.clients.get_by_id.return_value = None

    with pytest.raises(ClientNotFoundError):
        await service.list_client_notes(PRINCIPAL, client_id=CLIENT_ID)
    with pytest.raises(ClientNotFoundError):
        await service.create_note(
            PRINCIPAL, client_id=CLIENT_ID, title="Sneak", content="Blocked"
        )

    mock_uow.notes.add.assert_not_awaited()
    mock_uow.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_blank_title_or_content_raises_validation_error_without_saving(
    service: NoteService,
    mock_uow: MagicMock,
):
    with pytest.raises(ValidationDomainError):
        await service.create_note(
            PRINCIPAL, client_id=CLIENT_ID, title="   ", content="Valid"
        )

    mock_uow.notes.get_by_id.return_value = (make_note(), MEM_ID)
    with pytest.raises(ValidationDomainError):
        await service.update_note(PRINCIPAL, note_id=NOTE_ID, content="   ")

    mock_uow.notes.add.assert_not_awaited()
    mock_uow.notes.save.assert_not_awaited()
    mock_uow.commit.assert_not_awaited()
