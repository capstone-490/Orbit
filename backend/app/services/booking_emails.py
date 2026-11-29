# Below 50% AI-generated
"""Client email notices for Orbit meeting bookings and reschedules."""

from datetime import datetime
from zoneinfo import ZoneInfo

from app.core.config import settings
from app.dependencies.db import get_connection
from app.observability.logging_config import get_logger
from app.services.email import send_email

logger = get_logger(__name__)
BOOKING_TIME_ZONE = ZoneInfo("America/New_York")


def _format_start(start: datetime) -> str:
    return start.astimezone(BOOKING_TIME_ZONE).strftime(
        "%A, %B %d, %Y at %I:%M %p %Z"
    )


def _body(
    intro: str, start: datetime, meeting_uri: str | None, manage_url: str | None
) -> str:
    lines = [intro, "", f"When: {_format_start(start)}"]
    if meeting_uri:
        lines.append(f"Google Meet link: {meeting_uri}")
    if manage_url:
        lines.extend(["", f"Need a different time? Reschedule here: {manage_url}"])
    return "\n".join(lines)


def _send(to: str, subject: str, body: str, kind: str) -> None:
    # The local fallback in send_email logs full message bodies, which can contain
    # a bearer-like manage token. Never pass secret links to that fallback.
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
    to: str, name: str, start: datetime, meeting_uri: str | None, manage_url: str | None
) -> None:
    _send(
        to,
        "Your meeting is confirmed",
        _body(f"Hi {name}, your meeting is confirmed.", start, meeting_uri, manage_url),
        "booking confirmation",
    )


def send_reschedule_notice(
    to: str,
    name: str,
    new_start: datetime,
    meeting_uri: str | None,
    manage_url: str | None = None,
) -> None:
    _send(
        to,
        "Your meeting was rescheduled",
        _body(
            f"Hi {name}, your meeting has been rescheduled.",
            new_start,
            meeting_uri,
            manage_url,
        ),
        "reschedule notice",
    )


def notify_client_rescheduled(
    meeting_id: int,
    new_start: datetime,
    meeting_uri: str | None,
    manage_url: str | None = None,
) -> None:
    """Look up the meeting's client and email them the new time."""
    try:
        with get_connection() as conn, conn.cursor() as cur:
            cur.execute(
                """SELECT c.name, c.email, m.meeting_uri
                   FROM t_meetings m JOIN t_clients c ON c.id = m.client_id
                   WHERE m.id = %s""",
                (meeting_id,),
            )
            row = cur.fetchone()
    except Exception:
        logger.exception("Could not look up client for reschedule email")
        return
    if row is not None and row[1]:
        send_reschedule_notice(
            row[1], row[0], new_start, meeting_uri or row[2], manage_url
        )
