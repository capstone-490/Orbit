# Substantial AI assistance used; verified by running these tests and the linter.
"""Extra coverage for the manage-booking helpers and Orbit's client emails."""

from datetime import UTC, date, datetime
from unittest.mock import MagicMock

import httplib2
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from googleapiclient.errors import HttpError

from app.api.v1.routers import google_meet_integration as gmi
from app.api.versions import APIVersion, api_prefix
from app.main import app
from app.services import booking_emails

PREFIX = f"{api_prefix(APIVersion.V1)}/google-meet-integration"
public_client = TestClient(app)
START = datetime(2030, 6, 1, 13, 30, tzinfo=UTC)


@pytest.fixture(autouse=True)
def no_real_emails(monkeypatch):
    monkeypatch.setattr(gmi, "send_booking_confirmation", MagicMock())
    monkeypatch.setattr(gmi, "notify_client_rescheduled", MagicMock())


@pytest.fixture
def mock_db(monkeypatch):
    conn = MagicMock()
    cursor = MagicMock()
    conn.__enter__.return_value = conn
    conn.cursor.return_value.__enter__.return_value = cursor
    cursor.connection = conn
    monkeypatch.setattr(gmi, "get_connection", lambda: conn)
    return cursor


def _http_error(status):
    return HttpError(httplib2.Response({"status": status}), b"{}")


def _calendar_with_event(monkeypatch, event=None, error=None):
    calendar = MagicMock()
    get = calendar.events.return_value.get.return_value.execute
    if error:
        get.side_effect = error
    else:
        get.return_value = event
    monkeypatch.setattr(gmi, "_load_calendar_id", lambda _advisor_id: "orbit-cal")
    monkeypatch.setattr(gmi, "_get_valid_credentials", lambda _advisor_id: object())
    monkeypatch.setattr(gmi, "build", MagicMock(return_value=calendar))
    return calendar


# get_calendar_event_meeting_uri


def test_meeting_uri_lookup_without_orbit_calendar_returns_none(monkeypatch):
    monkeypatch.setattr(gmi, "_load_calendar_id", lambda _advisor_id: None)

    assert gmi._get_calendar_event_meeting_uri(1, "evt") is None


def test_meeting_uri_lookup_prefers_hangout_link(monkeypatch):
    _calendar_with_event(monkeypatch, {"hangoutLink": "https://meet.google.com/a"})

    assert gmi._get_calendar_event_meeting_uri(1, "evt") == "https://meet.google.com/a"


def test_meeting_uri_lookup_falls_back_to_video_entry_point(monkeypatch):
    event = {
        "conferenceData": {
            "entryPoints": [
                {"entryPointType": "phone", "uri": "tel:+1"},
                {"entryPointType": "video", "uri": "https://meet.google.com/b"},
            ]
        }
    }
    _calendar_with_event(monkeypatch, event)

    assert gmi._get_calendar_event_meeting_uri(1, "evt") == "https://meet.google.com/b"


def test_meeting_uri_lookup_without_any_link_returns_none(monkeypatch):
    _calendar_with_event(monkeypatch, {})

    assert gmi._get_calendar_event_meeting_uri(1, "evt") is None


@pytest.mark.parametrize("status", [404, 410])
def test_meeting_uri_lookup_missing_event_returns_none(monkeypatch, status):
    _calendar_with_event(monkeypatch, error=_http_error(status))

    assert gmi._get_calendar_event_meeting_uri(1, "evt") is None


def test_meeting_uri_lookup_google_error_returns_502(monkeypatch):
    _calendar_with_event(monkeypatch, error=_http_error(500))

    with pytest.raises(HTTPException) as error:
        gmi._get_calendar_event_meeting_uri(1, "evt")
    assert error.value.status_code == 502


# available_slot_labels


def test_available_slots_lists_every_free_slot(mock_db):
    mock_db.fetchall.return_value = []

    labels = gmi._available_slot_labels(1, date(2030, 6, 3), 30)

    assert labels == list(gmi.BOOKING_SLOT_LABELS)


def test_available_slots_hides_a_slot_taken_by_another_meeting(mock_db):
    # 09:30 America/New_York on 2030-06-03 is 13:30 UTC
    mock_db.fetchall.return_value = [(datetime(2030, 6, 3, 13, 30, tzinfo=UTC), 30)]

    labels = gmi._available_slot_labels(1, date(2030, 6, 3), 30)

    assert "09:30 AM" not in labels
    assert "10:30 AM" in labels


def test_available_slots_skips_slots_in_the_past(mock_db):
    mock_db.fetchall.return_value = []

    assert gmi._available_slot_labels(1, date(2020, 6, 3), 30) == []


def test_available_slots_can_ignore_the_meeting_being_rescheduled(mock_db):
    mock_db.fetchall.return_value = []

    gmi._available_slot_labels(1, date(2030, 6, 3), 30, exclude_meeting_id=42)

    params = mock_db.execute.call_args.args[1]
    assert params[1] == 42 and params[2] == 42


# public availability endpoints


def test_public_availability_endpoint_returns_slot_labels(monkeypatch):
    available = MagicMock(return_value=["09:30 AM"])
    monkeypatch.setattr(gmi, "_available_slot_labels", available)

    response = public_client.get(
        f"{PREFIX}/availability/1?selected_date=2030-06-03&duration_minutes=30"
    )

    assert response.status_code == 200
    assert response.json() == ["09:30 AM"]
    available.assert_called_once_with(1, date(2030, 6, 3), 30)


@pytest.mark.parametrize("minutes", [5, 500])
def test_public_availability_rejects_out_of_range_duration(minutes):
    response = public_client.get(
        f"{PREFIX}/availability/1?selected_date=2030-06-03&duration_minutes={minutes}"
    )

    assert response.status_code == 422


def test_managed_availability_uses_the_meetings_advisor_and_duration(monkeypatch):
    row = (42, 7, START, 30, "Scheduled", None, "Advisor One", None)
    monkeypatch.setattr(gmi, "_token_meeting", lambda _token: row)
    available = MagicMock(return_value=["10:30 AM"])
    monkeypatch.setattr(gmi, "_available_slot_labels", available)

    response = public_client.get(
        f"{PREFIX}/manage/some-token/availability?selected_date=2030-06-03"
    )

    assert response.status_code == 200
    assert response.json() == ["10:30 AM"]
    available.assert_called_once_with(7, date(2030, 6, 3), 30)


# manage booking: Meet link looked up from Google


def test_manage_booking_looks_up_and_saves_a_missing_meet_link(mock_db, monkeypatch):
    row = (42, 7, START, 30, "Scheduled", "evt-1", "Advisor One", None)
    monkeypatch.setattr(gmi, "_token_meeting", lambda _token: row)
    lookup = MagicMock(return_value="https://meet.google.com/new")
    monkeypatch.setattr(gmi, "_get_calendar_event_meeting_uri", lookup)

    response = public_client.get(f"{PREFIX}/manage/some-token")

    assert response.status_code == 200
    assert response.json()["meeting_uri"] == "https://meet.google.com/new"
    lookup.assert_called_once_with(7, "evt-1")
    query, params = mock_db.execute.call_args.args
    assert "UPDATE t_meetings SET meeting_uri" in query
    assert params == ("https://meet.google.com/new", 42)


def test_manage_booking_without_a_link_anywhere_saves_nothing(mock_db, monkeypatch):
    row = (42, 7, START, 30, "Scheduled", "evt-1", "Advisor One", None)
    monkeypatch.setattr(gmi, "_token_meeting", lambda _token: row)
    monkeypatch.setattr(gmi, "_get_calendar_event_meeting_uri", lambda *_args: None)

    response = public_client.get(f"{PREFIX}/manage/some-token")

    assert response.status_code == 200
    assert response.json()["meeting_uri"] is None
    mock_db.execute.assert_not_called()


# public reschedule: remaining rejections


def test_public_reschedule_unknown_token_returns_404(mock_db):
    mock_db.fetchone.return_value = None

    response = public_client.post(
        f"{PREFIX}/manage/nope/reschedule",
        json={"new_start": "2030-06-01T09:30:00-04:00"},
    )

    assert response.status_code == 404


def test_public_reschedule_meeting_cancelled_after_lookup_returns_404(mock_db):
    mock_db.fetchone.side_effect = [
        (1,),
        (42, 1, START, 30, "Cancelled", None, None),
    ]

    response = public_client.post(
        f"{PREFIX}/manage/a-secret/reschedule",
        json={"new_start": "2030-06-01T09:30:00-04:00"},
    )

    assert response.status_code == 404


@pytest.mark.parametrize(
    "new_start",
    [
        "2030-06-01T09:00:00-04:00",  # not one of the fixed slots
        "2030-06-01T09:30:30-04:00",  # seconds are not allowed
    ],
)
def test_public_reschedule_rejects_times_that_are_not_a_bookable_slot(
    mock_db, monkeypatch, new_start
):
    mock_db.fetchone.side_effect = [(1,), (42, 1, START, 30, "Scheduled", None, None)]
    available = MagicMock(return_value=["09:30 AM"])
    monkeypatch.setattr(gmi, "_available_slot_labels", available)

    response = public_client.post(
        f"{PREFIX}/manage/a-secret/reschedule", json={"new_start": new_start}
    )

    assert response.status_code == 409
    available.assert_not_called()


def test_public_reschedule_looks_up_the_meet_link_when_it_is_missing(
    mock_db, monkeypatch
):
    mock_db.fetchone.side_effect = [(1,), (42, 1, START, 30, "Scheduled", "evt", None)]
    monkeypatch.setattr(gmi, "_available_slot_labels", lambda *_args: ["09:30 AM"])
    monkeypatch.setattr(gmi, "update_calendar_event_time", lambda *_args: True)
    lookup = MagicMock(return_value="https://meet.google.com/x")
    monkeypatch.setattr(gmi, "_get_calendar_event_meeting_uri", lookup)

    response = public_client.post(
        f"{PREFIX}/manage/a-secret/reschedule",
        json={"new_start": "2030-06-01T09:30:00-04:00"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["meeting_uri"] == "https://meet.google.com/x"
    assert body["notification_status"] == "calendar_updated"


# notify_client_rescheduled


def _booking_emails_db(monkeypatch, row=None, error=None):
    conn = MagicMock()
    cursor = MagicMock()
    conn.__enter__.return_value = conn
    conn.cursor.return_value.__enter__.return_value = cursor
    cursor.fetchone.return_value = row
    if error:
        cursor.execute.side_effect = error
    monkeypatch.setattr(booking_emails, "get_connection", lambda: conn)
    return cursor


def test_notify_client_rescheduled_emails_the_meetings_client(monkeypatch):
    _booking_emails_db(monkeypatch, ("Cleo", "cleo@example.com", "https://meet/db"))
    send = MagicMock()
    monkeypatch.setattr(booking_emails, "send_reschedule_notice", send)

    booking_emails.notify_client_rescheduled(42, START, None, "https://x/m/t")

    send.assert_called_once_with(
        "cleo@example.com", "Cleo", START, "https://meet/db", "https://x/m/t"
    )


def test_notify_client_rescheduled_prefers_the_given_meet_link(monkeypatch):
    _booking_emails_db(monkeypatch, ("Cleo", "cleo@example.com", "https://meet/db"))
    send = MagicMock()
    monkeypatch.setattr(booking_emails, "send_reschedule_notice", send)

    booking_emails.notify_client_rescheduled(42, START, "https://meet/new")

    assert send.call_args.args[3] == "https://meet/new"


@pytest.mark.parametrize("row", [None, ("Cleo", "", None), ("Cleo", None, None)])
def test_notify_client_rescheduled_sends_nothing_without_an_address(monkeypatch, row):
    _booking_emails_db(monkeypatch, row)
    send = MagicMock()
    monkeypatch.setattr(booking_emails, "send_reschedule_notice", send)

    booking_emails.notify_client_rescheduled(42, START, None)

    send.assert_not_called()


def test_notify_client_rescheduled_survives_a_database_error(monkeypatch):
    _booking_emails_db(monkeypatch, error=RuntimeError("db down"))
    send = MagicMock()
    monkeypatch.setattr(booking_emails, "send_reschedule_notice", send)

    booking_emails.notify_client_rescheduled(42, START, None)

    send.assert_not_called()
