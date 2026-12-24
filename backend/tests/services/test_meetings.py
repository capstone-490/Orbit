from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import pytest

from app.dependencies.authentication import AuthPrincipal
from app.domain.entities import Client, Meeting, Note
from app.domain.enums import ClientStatus, MeetingCompletionStatus, MeetingMode
from app.domain.exceptions import (
    ClientNotFoundError,
    InvalidStateTransitionError,
    MeetingNotFoundError,
    ValidationDomainError,
)
from app.domain.structs import MeetingListItem, TimeWindow
from app.services.google_meet import GoogleMeetEventResult
from app.services.meetings import MeetingService

ORG_ID = UUID("11111111-1111-4111-8111-111111111111")
SUB_ID = UUID("22222222-2222-4222-8222-222222222222")
CLIENT_ID = UUID("33333333-3333-4333-8333-333333333333")
MEM_ID = UUID("44444444-4444-4444-8444-444444444444")
OTHER_MEM_ID = UUID("99999999-9999-4999-8999-999999999999")
MEETING_ID = UUID("66666666-6666-4666-8666-666666666666")
NOTE_ID = UUID("77777777-7777-4777-8777-777777777777")

NOW = datetime(2026, 11, 25, 14, 0, tzinfo=UTC)
WINDOW = TimeWindow(NOW + timedelta(days=1), NOW + timedelta(days=1, hours=1))
RESCHEDULED_WINDOW = TimeWindow(
    NOW + timedelta(days=2), NOW + timedelta(days=2, hours=1)
)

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
        "email": "alice@example.com",
        "primary_advisor_membership_id": MEM_ID,
        "status": ClientStatus.ACTIVE,
    }
    data.update(overrides)
    return Client(**data)


def make_meeting(**overrides) -> Meeting:
    data: dict[str, Any] = {
        "id": MEETING_ID,
        "organization_id": ORG_ID,
        "subscription_id": SUB_ID,
        "advisor_membership_id": MEM_ID,
        "organizer_membership_id": MEM_ID,
        "client_id": CLIENT_ID,
        "title": "Portfolio Review",
        "scheduled_window": WINDOW,
        "meeting_mode": MeetingMode.VIDEO,
        "is_busy": True,
        "completion_status": MeetingCompletionStatus.SCHEDULED,
    }
    data.update(overrides)
    return Meeting(**data)


def make_note(**overrides) -> Note:
    data: dict[str, Any] = {
        "id": NOTE_ID,
        "organization_id": ORG_ID,
        "subscription_id": SUB_ID,
        "client_id": CLIENT_ID,
        "title": "Prep Note",
        "content": "Review TFSA room.",
        "author_membership_id": MEM_ID,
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
    uow.notes = MagicMock(list_by_client=AsyncMock(return_value=[]))
    uow.meetings = MagicMock(
        get_by_id=AsyncMock(return_value=None),
        list_for_advisor=AsyncMock(return_value=[]),
        add=AsyncMock(),
        save=AsyncMock(),
    )
    uow.bookings = MagicMock(
        sync_from_internal_meeting_reschedule=AsyncMock(),
        cancel_by_internal_meeting=AsyncMock(),
    )
    uow.tasks = MagicMock(
        list_for_meeting=AsyncMock(return_value=[]),
        clear_meeting_link=AsyncMock(),
    )
    uow.outbox = MagicMock(
        enqueue_tuple_upserts=AsyncMock(),
        enqueue_tuple_revocations=AsyncMock(),
    )
    return uow


@pytest.fixture
def mock_google_meet() -> MagicMock:
    gm = MagicMock()
    gm.schedule_calendar_event = AsyncMock(
        return_value=GoogleMeetEventResult(
            external_calendar_id="cal_123",
            external_event_id="evt_456",
            meeting_url="https://meet.google.com/abc-defg-hij",
            meeting_code="abc-defg-hij",
            calendar_link="https://calendar.google.com/event?eid=456",
        )
    )
    gm.update_calendar_event = AsyncMock()
    gm.delete_calendar_event = AsyncMock()
    return gm


@pytest.fixture
def service(mock_uow: MagicMock, mock_google_meet: MagicMock) -> MeetingService:
    return MeetingService(mock_uow, google_meet=mock_google_meet)


# --- Basic Cases ---


@pytest.mark.asyncio
async def test_list_get_and_briefing_notes_scope_to_principal(
    service: MeetingService,
    mock_uow: MagicMock,
):
    meeting = make_meeting()
    note = make_note()
    list_item = MeetingListItem(meeting=meeting, client_display_name="Alice Client")
    mock_uow.meetings.list_for_advisor.return_value = [list_item]
    mock_uow.meetings.get_by_id.return_value = meeting
    mock_uow.notes.list_by_client.return_value = [note]

    listed = await service.list_meetings(PRINCIPAL, client_id=CLIENT_ID)
    fetched = await service.get_meeting(PRINCIPAL, meeting_id=MEETING_ID)
    notes = await service.get_briefing_notes(PRINCIPAL, meeting_id=MEETING_ID)

    assert listed == [list_item]
    assert fetched is meeting
    assert notes == [note]
    mock_uow.set_tenant_context.assert_awaited_with(
        ORG_ID, actor_id=MEM_ID, actor_type="membership"
    )
    mock_uow.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_list_meetings_forwards_date_range_and_rejects_invalid_bounds(
    service: MeetingService,
    mock_uow: MagicMock,
) -> None:
    start = datetime(2026, 12, 1, 0, 0, tzinfo=UTC)
    end = datetime(2027, 1, 1, 0, 0, tzinfo=UTC)

    await service.list_meetings(PRINCIPAL, start_after=start, end_before=end)

    mock_uow.meetings.list_for_advisor.assert_awaited_once_with(
        ORG_ID,
        SUB_ID,
        MEM_ID,
        client_id=None,
        completion_status=None,
        start_after=start,
        end_before=end,
        limit=50,
        offset=0,
    )

    with pytest.raises(ValidationDomainError, match="strictly after"):
        await service.list_meetings(PRINCIPAL, start_after=end, end_before=start)

    with pytest.raises(ValidationDomainError, match="timezone"):
        await service.list_meetings(PRINCIPAL, start_after=datetime(2026, 12, 1, 0, 0))


@pytest.mark.asyncio
async def test_create_meeting_persists_and_enqueues_authz_tuples(
    service: MeetingService,
    mock_uow: MagicMock,
    mock_google_meet: MagicMock,
):
    created = await service.create_meeting(
        PRINCIPAL,
        title="  Quarterly Check-in  ",
        scheduled_window=WINDOW,
        client_id=CLIENT_ID,
    )

    assert created.title == "Quarterly Check-in"
    assert created.advisor_membership_id == MEM_ID
    assert created.completion_status == MeetingCompletionStatus.SCHEDULED
    mock_google_meet.schedule_calendar_event.assert_not_awaited()
    mock_uow.meetings.add.assert_awaited_once_with(created)
    mock_uow.outbox.enqueue_tuple_upserts.assert_awaited_once()
    mock_uow.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_reschedule_cancel_and_delete_meeting(
    service: MeetingService,
    mock_uow: MagicMock,
):
    meeting = make_meeting()
    mock_uow.meetings.get_by_id.return_value = meeting

    rescheduled = await service.reschedule_meeting(
        PRINCIPAL, meeting_id=MEETING_ID, new_window=RESCHEDULED_WINDOW, now=NOW
    )
    assert rescheduled.scheduled_window == RESCHEDULED_WINDOW
    assert rescheduled.completion_status == MeetingCompletionStatus.RESCHEDULED
    mock_uow.bookings.sync_from_internal_meeting_reschedule.assert_awaited_once_with(
        organization_id=ORG_ID,
        subscription_id=SUB_ID,
        internal_meeting_id=MEETING_ID,
        new_slot=RESCHEDULED_WINDOW,
    )

    cancelled = await service.update_completion_status(
        PRINCIPAL,
        meeting_id=MEETING_ID,
        completion_status=MeetingCompletionStatus.CANCELLED,
        now=NOW,
    )
    assert cancelled.completion_status == MeetingCompletionStatus.CANCELLED
    mock_uow.tasks.clear_meeting_link.assert_awaited_once_with(
        ORG_ID, SUB_ID, MEM_ID, MEETING_ID
    )
    assert cancelled.is_busy is False

    await service.delete_meeting(PRINCIPAL, meeting_id=MEETING_ID, now=NOW)
    assert meeting.deleted_at == NOW
    assert mock_uow.bookings.cancel_by_internal_meeting.await_count == 2
    mock_uow.outbox.enqueue_tuple_revocations.assert_awaited_once()
    assert mock_uow.commit.await_count == 3


# --- Edge Cases ---


@pytest.mark.asyncio
async def test_create_meeting_with_google_meet_attaches_conference_details(
    service: MeetingService,
    mock_uow: MagicMock,
    mock_google_meet: MagicMock,
):
    created = await service.create_meeting(
        PRINCIPAL,
        title="Video Review",
        scheduled_window=WINDOW,
        client_id=CLIENT_ID,
        agenda="Walk through tax plan",
        create_google_meet=True,
    )

    mock_google_meet.schedule_calendar_event.assert_awaited_once_with(
        PRINCIPAL,
        title="Video Review",
        window=WINDOW,
        attendee_email="alice@example.com",
        attendee_name="Alice Client",
        description="Walk through tax plan",
    )
    assert created.meeting_url == "https://meet.google.com/abc-defg-hij"
    assert created.meeting_code == "abc-defg-hij"
    assert created.external_event_id == "evt_456"
    assert created.location_or_platform == "Google Meet"
    mock_uow.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_briefing_notes_returns_empty_when_meeting_has_no_client(
    service: MeetingService,
    mock_uow: MagicMock,
):
    mock_uow.meetings.get_by_id.return_value = make_meeting(client_id=None)

    assert await service.get_briefing_notes(PRINCIPAL, meeting_id=MEETING_ID) == []
    mock_uow.notes.list_by_client.assert_not_awaited()


# --- Failure Cases ---


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "returned_meeting",
    [None, make_meeting(advisor_membership_id=OTHER_MEM_ID)],
    ids=["missing", "other_advisor"],
)
async def test_inaccessible_meeting_raises_not_found_without_mutating(
    service: MeetingService,
    mock_uow: MagicMock,
    returned_meeting: Meeting | None,
):
    mock_uow.meetings.get_by_id.return_value = returned_meeting

    with pytest.raises(MeetingNotFoundError):
        await service.get_meeting(PRINCIPAL, meeting_id=MEETING_ID)
    with pytest.raises(MeetingNotFoundError):
        await service.get_briefing_notes(PRINCIPAL, meeting_id=MEETING_ID)
    with pytest.raises(MeetingNotFoundError):
        await service.reschedule_meeting(
            PRINCIPAL, meeting_id=MEETING_ID, new_window=RESCHEDULED_WINDOW, now=NOW
        )
    with pytest.raises(MeetingNotFoundError):
        await service.update_completion_status(
            PRINCIPAL,
            meeting_id=MEETING_ID,
            completion_status=MeetingCompletionStatus.COMPLETED,
        )
    with pytest.raises(MeetingNotFoundError):
        await service.delete_meeting(PRINCIPAL, meeting_id=MEETING_ID, now=NOW)

    mock_uow.meetings.save.assert_not_awaited()
    mock_uow.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_meeting_for_inaccessible_client_fails_before_google_call(
    service: MeetingService,
    mock_uow: MagicMock,
    mock_google_meet: MagicMock,
):
    mock_uow.clients.get_by_id.return_value = None

    with pytest.raises(ClientNotFoundError):
        await service.create_meeting(
            PRINCIPAL,
            title="Unauthorized Meet",
            scheduled_window=WINDOW,
            client_id=CLIENT_ID,
            create_google_meet=True,
        )

    mock_google_meet.schedule_calendar_event.assert_not_awaited()
    mock_uow.meetings.add.assert_not_awaited()
    mock_uow.commit.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "target_window", "expected_exc"),
    [
        (
            MeetingCompletionStatus.COMPLETED,
            RESCHEDULED_WINDOW,
            InvalidStateTransitionError,
        ),
        (
            MeetingCompletionStatus.SCHEDULED,
            TimeWindow(NOW - timedelta(hours=2), NOW - timedelta(hours=1)),
            ValidationDomainError,
        ),
    ],
    ids=["completed_meeting", "past_window"],
)
async def test_reschedule_rejects_invalid_state_or_past_slot(
    service: MeetingService,
    mock_uow: MagicMock,
    status: MeetingCompletionStatus,
    target_window: TimeWindow,
    expected_exc: type[Exception],
):
    mock_uow.meetings.get_by_id.return_value = make_meeting(completion_status=status)

    with pytest.raises(expected_exc):
        await service.reschedule_meeting(
            PRINCIPAL, meeting_id=MEETING_ID, new_window=target_window, now=NOW
        )

    mock_uow.meetings.save.assert_not_awaited()
    mock_uow.commit.assert_not_awaited()
