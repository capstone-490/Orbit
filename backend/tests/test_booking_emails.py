# Below 50% AI-generated
from datetime import UTC, datetime
from unittest.mock import MagicMock

from app.services import booking_emails

START = datetime(2030, 6, 1, 13, 30, tzinfo=UTC)


def test_confirmation_contains_time_meet_link_and_manage_link(monkeypatch):
    monkeypatch.setattr(booking_emails.settings, "SMTP_HOST", "smtp.example.test")
    send = MagicMock()
    monkeypatch.setattr(booking_emails, "send_email", send)

    booking_emails.send_booking_confirmation(
        "c@example.com", "Cleo", START, "https://meet.google.com/abc", "https://x/m/t"
    )

    to, subject, body = send.call_args.args
    assert to == "c@example.com"
    assert "confirmed" in subject
    assert "09:30 AM" in body
    assert "https://meet.google.com/abc" in body
    assert "https://x/m/t" in body


def test_reschedule_notice_says_rescheduled(monkeypatch):
    monkeypatch.setattr(booking_emails.settings, "SMTP_HOST", "smtp.example.test")
    send = MagicMock()
    monkeypatch.setattr(booking_emails, "send_email", send)

    booking_emails.send_reschedule_notice("c@example.com", "Cleo", START, None)

    _to, subject, body = send.call_args.args
    assert "rescheduled" in subject
    assert "Google Meet link" not in body


def test_email_failure_never_raises(monkeypatch):
    monkeypatch.setattr(booking_emails.settings, "SMTP_HOST", "smtp.example.test")
    monkeypatch.setattr(
        booking_emails, "send_email", MagicMock(side_effect=RuntimeError("boom"))
    )

    booking_emails.send_booking_confirmation("c@example.com", "Cleo", START, None, None)
    booking_emails.send_reschedule_notice("c@example.com", "Cleo", START, None)


def test_no_provider_does_not_log_secret_manage_link(monkeypatch, caplog):
    monkeypatch.setattr(booking_emails.settings, "RESEND_API_KEY", "")
    monkeypatch.setattr(booking_emails.settings, "SMTP_HOST", "")
    monkeypatch.setattr(booking_emails, "send_email", MagicMock())
    secret_url = "https://orbit.example/manage-booking/private-token"

    booking_emails.send_booking_confirmation(
        "c@example.com", "Cleo", START, None, secret_url
    )

    booking_emails.send_email.assert_not_called()
    assert "private-token" not in caplog.text


def _mock_meeting_lookup(monkeypatch):
    connection = MagicMock()
    connection.__enter__.return_value = connection
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = (
        "advisor@example.com",
        "Advisor One",
        "Cleo Client",
        "cleo@example.com",
        START,
        "https://meet.google.com/abc",
    )
    monkeypatch.setattr(booking_emails, "get_connection", lambda: connection)
    monkeypatch.setattr(booking_emails.settings, "SMTP_HOST", "smtp.example.test")
    return cursor


def test_advisor_gets_booking_notice_with_client_time_and_meet_link(monkeypatch):
    cursor = _mock_meeting_lookup(monkeypatch)
    send = MagicMock()
    monkeypatch.setattr(booking_emails, "send_email", send)

    booking_emails.notify_advisor_booking(42, START, "https://meet.google.com/abc")

    cursor.execute.assert_called_once()
    to, subject, body = send.call_args.args
    assert to == "advisor@example.com"
    assert "booked" in subject
    assert "Cleo Client" in body
    assert "cleo@example.com" in body
    assert "09:30 AM" in body
    assert "https://meet.google.com/abc" in body


def test_advisor_gets_client_reschedule_notice(monkeypatch):
    _mock_meeting_lookup(monkeypatch)
    send = MagicMock()
    monkeypatch.setattr(booking_emails, "send_email", send)
    new_start = datetime(2030, 6, 2, 14, 0, tzinfo=UTC)

    booking_emails.notify_advisor_rescheduled(42, new_start, None)

    to, subject, body = send.call_args.args
    assert to == "advisor@example.com"
    assert "rescheduled" in subject
    assert "Cleo Client" in body
    assert "June 02, 2030" in body
    assert "https://meet.google.com/abc" in body


def test_advisor_lookup_failure_skips_email(monkeypatch, caplog):
    def broken_connection():
        raise RuntimeError("db down")

    monkeypatch.setattr(booking_emails, "get_connection", broken_connection)
    monkeypatch.setattr(booking_emails.settings, "SMTP_HOST", "smtp.example.test")
    send = MagicMock()
    monkeypatch.setattr(booking_emails, "send_email", send)

    booking_emails.notify_advisor_booking(42, START, None)

    send.assert_not_called()
    assert "Could not look up advisor" in caplog.text


def test_advisor_notice_without_any_meet_link(monkeypatch):
    cursor = _mock_meeting_lookup(monkeypatch)
    cursor.fetchone.return_value = (
        "advisor@example.com",
        "Advisor One",
        "Cleo Client",
        "cleo@example.com",
        START,
        None,
    )
    send = MagicMock()
    monkeypatch.setattr(booking_emails, "send_email", send)

    booking_emails.notify_advisor_booking(42, START, None)

    _to, _subject, body = send.call_args.args
    assert "Google Meet link" not in body
