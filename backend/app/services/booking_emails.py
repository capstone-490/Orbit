# Below 50% AI-generated
"""Client and advisor email notices for Orbit meeting bookings and reschedules."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.core.config import settings
from app.observability.logging_config import get_logger
from app.services.email import send_email

logger = get_logger(__name__)
DEFAULT_TIME_ZONE = ZoneInfo("America/Toronto")


def _resolve_tz(tz_name: str | None) -> ZoneInfo:
    if not tz_name:
        return DEFAULT_TIME_ZONE
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError, ValueError:
        return DEFAULT_TIME_ZONE


def _format_start(start: datetime, tz_name: str | None = None) -> str:
    return start.astimezone(_resolve_tz(tz_name)).strftime(
        "%A, %B %d, %Y at %I:%M %p %Z"
    )


def _body(
    intro: str,
    start: datetime,
    *,
    timezone: str | None = None,
    meeting_url: str | None = None,
    manage_url: str | None = None,
) -> str:
    lines = [intro, "", f"When: {_format_start(start, timezone)}"]
    if meeting_url:
        lines.append(f"Meeting link: {meeting_url}")
    if manage_url:
        lines.extend(
            ["", f"Need a different time? Manage your booking here: {manage_url}"]
        )
    return "\n".join(lines)


def _send(to: str, subject: str, body: str, kind: str) -> None:
    if not settings.RESEND_API_KEY and not settings.SMTP_HOST:
        logger.warning(
            "%s email not sent because no email provider is configured.", kind
        )
        return
    try:
        send_email(to, subject, body)
    except Exception:
        logger.exception("Could not send %s email", kind)


def send_booking_confirmation(
    *,
    to: str,
    recipient_name: str,
    start: datetime,
    timezone: str | None = None,
    meeting_url: str | None = None,
    manage_url: str | None = None,
) -> None:
    _send(
        to,
        "Your meeting is confirmed",
        _body(
            f"Hi {recipient_name}, your meeting is confirmed.",
            start,
            timezone=timezone,
            meeting_url=meeting_url,
            manage_url=manage_url,
        ),
        "booking confirmation",
    )


def send_cancellation_notice(
    *,
    to: str,
    recipient_name: str,
    start: datetime,
    timezone: str | None = None,
    reason: str | None = None,
) -> None:
    lines = [
        f"Hi {recipient_name}, your meeting has been cancelled.",
        "",
        f"Originally scheduled for: {_format_start(start, timezone)}",
    ]
    if reason:
        lines.append(f"Reason: {reason}")
    _send(to, "Your meeting was cancelled", "\n".join(lines), "cancellation notice")


def send_advisor_cancellation_notice(
    *,
    advisor_email: str,
    advisor_name: str,
    client_name: str,
    client_email: str | None,
    start: datetime,
    advisor_timezone: str | None = None,
    reason: str | None = None,
) -> None:
    client_line = (
        f"Client: {client_name} ({client_email})"
        if client_email
        else f"Client: {client_name}"
    )
    lines = [
        f"Hi {advisor_name},",
        "",
        "A client cancelled their meeting with you.",
        client_line,
        f"Originally scheduled for: {_format_start(start, advisor_timezone)}",
    ]
    if reason:
        lines.append(f"Reason: {reason}")
    _send(
        advisor_email,
        "A client cancelled a meeting",
        "\n".join(lines),
        "advisor cancellation notice",
    )


def send_reschedule_notice(
    *,
    to: str,
    recipient_name: str,
    new_start: datetime,
    timezone: str | None = None,
    meeting_url: str | None = None,
    manage_url: str | None = None,
) -> None:
    _send(
        to,
        "Your meeting was rescheduled",
        _body(
            f"Hi {recipient_name}, your meeting has been rescheduled.",
            new_start,
            timezone=timezone,
            meeting_url=meeting_url,
            manage_url=manage_url,
        ),
        "reschedule notice",
    )


def send_advisor_booking_notice(
    *,
    advisor_email: str,
    advisor_name: str,
    client_name: str,
    client_email: str,
    start: datetime,
    advisor_timezone: str | None = None,
    meeting_url: str | None = None,
    rescheduled: bool = False,
) -> None:
    subject = (
        "A client rescheduled a meeting" if rescheduled else "A client booked a meeting"
    )
    intro = (
        "A client rescheduled their meeting with you."
        if rescheduled
        else "A client booked a meeting with you."
    )
    lines = [
        f"Hi {advisor_name},",
        "",
        intro,
        f"Client: {client_name} ({client_email})",
        f"When: {_format_start(start, advisor_timezone)}",
    ]
    if meeting_url:
        lines.append(f"Meeting link: {meeting_url}")
    _send(
        advisor_email,
        subject,
        "\n".join(lines),
        "advisor reschedule notice" if rescheduled else "advisor booking notice",
    )
