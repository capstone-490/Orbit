# Above 50% AI-generated
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest

from app.services import booking_emails

START = datetime(2030, 6, 1, 13, 30, tzinfo=UTC)
MEET_URL = "https://meet.google.com/abc-defg-hij"


@pytest.mark.parametrize(
    ("slug", "presentation"),
    [
        ("corporate_introduction", "Corporate Introduction"),
        ("investment_education", "FC1 — Investment Education"),
        ("tax_education", "FC2 — Tax Education"),
        ("insurance_education", "FC3 — Insurance Education"),
        ("financial_plan", "Financial Plan"),
    ],
)
def test_reminder_uses_presentation_specific_content(
    monkeypatch, slug: str, presentation: str
):
    send = MagicMock(return_value=True)
    monkeypatch.setattr(booking_emails, "send_email", send)

    result = booking_emails.send_meeting_reminder(
        to="client@example.com",
        recipient_name="Casey Client",
        presentation_slug=slug,
        meeting_id="meeting-123",
        start=START,
        end=START + timedelta(minutes=30),
        timezone="America/Toronto",
        meeting_url=MEET_URL,
    )

    subject, body = send.call_args.args[1:]
    attachment = send.call_args.kwargs["attachments"][0]
    invite = attachment.content.decode("utf-8")
    assert result is True
    assert presentation in subject
    assert presentation in body
    assert "What we'll cover:" in body
    assert "What to bring:" in body
    assert MEET_URL in body
    assert attachment.filename == "meeting.ics"
    assert "METHOD:REQUEST" in invite
    assert "DTSTART:20300601T133000Z" in invite
    assert "UID:meeting-123@orbit" in invite
    assert MEET_URL in invite
    assert "ORGANIZER:mailto:" in invite
    assert "ATTENDEE;RSVP=TRUE:mailto:client@example.com" in invite
    assert "don't email account numbers" in body
    assert send.call_args.kwargs["fallback_on_provider_error"] is False


def test_reminder_uses_generic_agenda_for_advisor_scheduled_meeting(monkeypatch):
    send = MagicMock(return_value=True)
    monkeypatch.setattr(booking_emails, "send_email", send)

    booking_emails.send_meeting_reminder(
        to="client@example.com",
        recipient_name="Casey Client",
        presentation_slug="custom_advisor_meeting",
        meeting_id="meeting-456",
        start=START,
        end=START + timedelta(minutes=45),
        timezone="America/New_York",
        meeting_url=None,
        meeting_title="Annual Financial Review",
        meeting_description="Review savings goals and account options.",
        meeting_mode="phone",
    )

    subject, body = send.call_args.args[1:]
    invite = send.call_args.kwargs["attachments"][0].content.decode("utf-8")
    assert "Annual Financial Review" in subject
    assert "Review savings goals and account options." in body
    assert "Any documents your advisor specifically asked you to bring" in body
    assert "Your advisor will call you at the scheduled time." in body
    assert "UID:meeting-456@orbit" in invite


def test_reminder_formats_start_in_client_timezone_across_daylight_saving():
    dst_start = datetime(2030, 3, 10, 7, 30, tzinfo=UTC)

    formatted = booking_emails._format_start(dst_start, "America/Toronto")

    assert "03:30 AM EDT" in formatted


def test_reminder_rejects_untrusted_meeting_url(monkeypatch):
    send = MagicMock(return_value=True)
    monkeypatch.setattr(booking_emails, "send_email", send)

    booking_emails.send_meeting_reminder(
        to="client@example.com",
        recipient_name="Casey Client",
        presentation_slug="tax_education",
        meeting_id="meeting-123",
        start=START,
        end=START + timedelta(minutes=30),
        timezone="UTC",
        meeting_url="https://meet.google.com.evil.example/secret",
    )

    body = send.call_args.args[2]
    invite = send.call_args.kwargs["attachments"][0].content.decode("utf-8")
    assert "meet.google.com.evil.example" not in body
    assert "meet.google.com.evil.example" not in invite
    assert "share the meeting link separately" in body


@pytest.mark.parametrize(
    ("meeting_mode", "instructions"),
    [
        ("phone", "Your advisor will call you at the scheduled time."),
        (
            "in_person",
            "Your meeting is in person. Please confirm the location with your advisor.",
        ),
    ],
)
def test_reminder_uses_meeting_type_details_and_mode(
    monkeypatch, meeting_mode: str, instructions: str
):
    send = MagicMock(return_value=True)
    monkeypatch.setattr(booking_emails, "send_email", send)

    booking_emails.send_meeting_reminder(
        to="client@example.com",
        recipient_name=None,
        presentation_slug="tax_education",
        meeting_id="meeting-123",
        start=START,
        end=START + timedelta(minutes=30),
        timezone="UTC",
        meeting_url=MEET_URL,
        meeting_title="Advisor's custom session",
        meeting_description="Review the client's selected topics.",
        meeting_mode=meeting_mode,
    )

    subject, body = send.call_args.args[1:]
    invite = send.call_args.kwargs["attachments"][0].content.decode("utf-8")
    assert "Advisor's custom session" in subject
    assert "Review the client's selected topics." in body
    assert instructions in body
    assert MEET_URL not in body
    assert MEET_URL not in invite


def test_reminder_failure_does_not_log_client_details(monkeypatch, caplog):
    send = MagicMock(return_value=False)
    monkeypatch.setattr(booking_emails, "send_email", send)

    sent = booking_emails.send_meeting_reminder(
        to="client@example.com",
        recipient_name="Casey Client",
        presentation_slug="tax_education",
        meeting_id="meeting-123",
        start=START,
        end=START + timedelta(minutes=30),
        timezone="UTC",
        meeting_url="https://meet.google.com/private-meeting",
    )

    assert sent is False
    assert "client@example.com" not in caplog.text
    assert "Casey Client" not in caplog.text
    assert "private-meeting" not in caplog.text
