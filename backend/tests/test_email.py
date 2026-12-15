# Below 50% AI-generated
"""Tests for the email delivery service."""

from unittest.mock import MagicMock

import pytest

from app.services import email as email_service
from app.services.email import EmailAttachment


@pytest.fixture
def email_settings(monkeypatch):
    """Reset email settings before each test."""
    monkeypatch.setattr(email_service.settings, "RESEND_API_KEY", None)
    monkeypatch.setattr(
        email_service.settings,
        "RESEND_FROM_EMAIL",
        "Orbit <test@example.com>",
    )
    monkeypatch.setattr(email_service.settings, "SMTP_HOST", None)
    monkeypatch.setattr(email_service.settings, "SMTP_PORT", 587)
    monkeypatch.setattr(email_service.settings, "SMTP_FROM", "no-reply@example.com")
    monkeypatch.setattr(email_service.settings, "SMTP_USERNAME", None)
    monkeypatch.setattr(email_service.settings, "SMTP_PASSWORD", None)


def test_send_email_uses_resend(email_settings, monkeypatch):
    monkeypatch.setattr(email_service.settings, "RESEND_API_KEY", "test-key")
    send = MagicMock()
    monkeypatch.setattr(email_service.resend.Emails, "send", send)

    email_service.send_email("user@example.com", "Subject", "Body")

    assert email_service.resend.api_key == "test-key"
    send.assert_called_once_with(
        {
            "from": "Orbit <test@example.com>",
            "to": ["user@example.com"],
            "subject": "Subject",
            "text": "Body",
        }
    )


def test_send_email_logs_resend_success(email_settings, monkeypatch, caplog):
    monkeypatch.setattr(email_service.settings, "RESEND_API_KEY", "test-key")
    monkeypatch.setattr(email_service.resend.Emails, "send", MagicMock())

    with caplog.at_level("INFO"):
        email_service.send_email("user@example.com", "Subject", "Body")

    assert "Email accepted by Resend" in caplog.text


def test_send_email_handles_resend_failure(email_settings, monkeypatch, caplog):
    monkeypatch.setattr(email_service.settings, "RESEND_API_KEY", "test-key")
    send = MagicMock(
        side_effect=email_service.resend.exceptions.ValidationError(
            "Resend unavailable", "ValidationError", 400
        )
    )
    monkeypatch.setattr(email_service.resend.Emails, "send", send)

    with caplog.at_level("ERROR"):
        email_service.send_email("user@example.com", "Subject", "Body")

    assert "Failed to send email through Resend" in caplog.text
    assert "Resend unavailable" not in caplog.text


def test_send_email_uses_smtp_with_authentication(email_settings, monkeypatch):
    monkeypatch.setattr(email_service.settings, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(email_service.settings, "SMTP_USERNAME", "test-user")
    monkeypatch.setattr(email_service.settings, "SMTP_PASSWORD", "test-password")

    smtp = MagicMock()
    smtp_context = MagicMock()
    smtp.__enter__.return_value = smtp_context

    smtp_constructor = MagicMock(return_value=smtp)
    monkeypatch.setattr(email_service.smtplib, "SMTP", smtp_constructor)

    email_service.send_email("user@example.com", "Subject", "Body")

    smtp_constructor.assert_called_once_with("smtp.example.com", 587, timeout=10)
    smtp_context.starttls.assert_called_once()
    smtp_context.login.assert_called_once_with("test-user", "test-password")
    smtp_context.send_message.assert_called_once()

    message = smtp_context.send_message.call_args.args[0]
    assert message["To"] == "user@example.com"
    assert message["Subject"] == "Subject"
    assert message.get_content().strip() == "Body"


def test_send_email_uses_smtp_without_authentication(email_settings, monkeypatch):
    monkeypatch.setattr(email_service.settings, "SMTP_HOST", "smtp.example.com")

    smtp = MagicMock()
    smtp_context = MagicMock()
    smtp.__enter__.return_value = smtp_context

    monkeypatch.setattr(email_service.smtplib, "SMTP", MagicMock(return_value=smtp))

    email_service.send_email("user@example.com", "Subject", "Body")

    smtp_context.starttls.assert_called_once()
    smtp_context.login.assert_not_called()
    smtp_context.send_message.assert_called_once()


def test_send_email_includes_calendar_attachment_over_smtp(email_settings, monkeypatch):
    monkeypatch.setattr(email_service.settings, "SMTP_HOST", "smtp.example.com")
    smtp = MagicMock()
    smtp_context = MagicMock()
    smtp.__enter__.return_value = smtp_context
    monkeypatch.setattr(email_service.smtplib, "SMTP", MagicMock(return_value=smtp))

    sent = email_service.send_email(
        "user@example.com",
        "Meeting reminder",
        "Reminder body",
        attachments=(
            EmailAttachment(
                filename="meeting.ics",
                content="BEGIN:VCALENDAR\r\nSUMMARY:Plan \u2014 review\r\nEND:VCALENDAR\r\n".encode(),
                content_type="text/calendar; method=REQUEST; charset=UTF-8",
            ),
        ),
    )

    message = smtp_context.send_message.call_args.args[0]
    attachment = next(part for part in message.walk() if part.get_filename())
    assert sent is True
    assert attachment.get_filename() == "meeting.ics"
    assert attachment.get_content_type() == "text/calendar"
    assert attachment.get_param("method") == "REQUEST"
    assert attachment.get_content().splitlines() == [
        "BEGIN:VCALENDAR",
        "SUMMARY:Plan \u2014 review",
        "END:VCALENDAR",
    ]


def test_send_email_rejects_invalid_utf8_text_attachment(email_settings, monkeypatch):
    monkeypatch.setattr(email_service.settings, "SMTP_HOST", "smtp.example.com")
    smtp = MagicMock()
    monkeypatch.setattr(email_service.smtplib, "SMTP", MagicMock(return_value=smtp))

    sent = email_service.send_email(
        "user@example.com",
        "Meeting reminder",
        "Reminder body",
        attachments=(
            EmailAttachment(
                filename="meeting.ics",
                content=b"\xff",
                content_type="text/calendar; method=REQUEST; charset=UTF-8",
            ),
        ),
    )

    assert sent is False
    smtp.assert_not_called()


def test_send_email_encodes_attachments_for_resend(email_settings, monkeypatch):
    monkeypatch.setattr(email_service.settings, "RESEND_API_KEY", "test-key")
    send = MagicMock()
    monkeypatch.setattr(email_service.resend.Emails, "send", send)

    sent = email_service.send_email(
        "user@example.com",
        "Meeting reminder",
        "Reminder body",
        attachments=(
            EmailAttachment(
                filename="meeting.ics",
                content=b"calendar contents",
                content_type="text/calendar",
            ),
        ),
    )

    assert sent is True
    attachment = send.call_args.args[0]["attachments"][0]
    assert attachment["filename"] == "meeting.ics"
    assert attachment["content"] == "Y2FsZW5kYXIgY29udGVudHM="
    assert attachment["content_type"] == "text/calendar"


def test_send_email_rejects_header_injection(email_settings, monkeypatch, caplog):
    monkeypatch.setattr(email_service.settings, "SMTP_HOST", "smtp.example.com")
    smtp = MagicMock()
    monkeypatch.setattr(email_service.smtplib, "SMTP", MagicMock(return_value=smtp))

    sent = email_service.send_email(
        "user@example.com\r\nBcc: other@example.com", "Subject", "Body"
    )

    assert sent is False
    smtp.assert_not_called()
    assert "other@example.com" not in caplog.text


def test_send_email_handles_smtp_failure(email_settings, monkeypatch, caplog):
    monkeypatch.setattr(email_service.settings, "SMTP_HOST", "smtp.example.com")

    smtp = MagicMock()
    smtp.__enter__.side_effect = email_service.smtplib.SMTPException("SMTP unavailable")

    monkeypatch.setattr(email_service.smtplib, "SMTP", MagicMock(return_value=smtp))

    with caplog.at_level("ERROR"):
        email_service.send_email("user@example.com", "Subject", "Body")

    assert "Failed to send email through SMTP" in caplog.text
    assert "SMTP unavailable" not in caplog.text


def test_send_email_local_fallback_does_not_log_message_contents(
    email_settings, caplog
):
    recipient = "client@example.com\r\nERROR forged log entry"
    subject = "Sensitive subject"
    body = "Secret manage token: do-not-log-this"

    with caplog.at_level("WARNING"):
        email_service.send_email(recipient, subject, body)

    assert "No email provider configured" in caplog.text
    assert recipient not in caplog.text
    assert "forged log entry" not in caplog.text
    assert subject not in caplog.text
    assert "do-not-log-this" not in caplog.text


def test_send_email_prefers_resend_over_smtp(email_settings, monkeypatch):
    monkeypatch.setattr(email_service.settings, "RESEND_API_KEY", "test-key")
    monkeypatch.setattr(email_service.settings, "SMTP_HOST", "smtp.example.com")

    resend_send = MagicMock()
    smtp_constructor = MagicMock()

    monkeypatch.setattr(email_service.resend.Emails, "send", resend_send)
    monkeypatch.setattr(email_service.smtplib, "SMTP", smtp_constructor)

    email_service.send_email("user@example.com", "Subject", "Body")

    resend_send.assert_called_once()
    smtp_constructor.assert_not_called()


def test_send_email_falls_back_to_smtp_after_resend_failure(
    email_settings, monkeypatch, caplog
):
    monkeypatch.setattr(email_service.settings, "RESEND_API_KEY", "test-key")
    monkeypatch.setattr(email_service.settings, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(email_service.settings, "SMTP_USERNAME", "test-user")
    monkeypatch.setattr(email_service.settings, "SMTP_PASSWORD", "test-password")
    monkeypatch.setattr(
        email_service.resend.Emails,
        "send",
        MagicMock(
            side_effect=email_service.resend.exceptions.ValidationError(
                "Resend rejected sender", "ValidationError", 400
            )
        ),
    )

    smtp = MagicMock()
    smtp_context = MagicMock()
    smtp.__enter__.return_value = smtp_context
    monkeypatch.setattr(email_service.smtplib, "SMTP", MagicMock(return_value=smtp))

    with caplog.at_level("WARNING"):
        email_service.send_email("user@example.com", "Subject", "Body")

    smtp_context.login.assert_called_once_with("test-user", "test-password")
    smtp_context.send_message.assert_called_once()
    assert "Trying configured SMTP fallback" in caplog.text
