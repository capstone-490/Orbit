# Below 50% AI-generated
"""Client and advisor email notices for Orbit meeting bookings and reschedules."""

from datetime import datetime
from zoneinfo import ZoneInfo

from app.core.config import settings
from app.dependencies.db import get_connection
from app.observability.logging_config import get_logger
from app.services.email import send_email

logger = get_logger(__name__)
BOOKING_TIME_ZONE = ZoneInfo("America/New_York")


def _format_start(start: datetime) -> str:
    return start.astimezone(BOOKING_TIME_ZONE).strftime("%A, %B %d, %Y at %I:%M %p %Z")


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


def _advisor_meeting_details(meeting_id: int):
    try:
        with get_connection() as conn, conn.cursor() as cur:
            cur.execute(
                """SELECT a.email, a.username, c.name, c.email,
                          m.meeting_date, m.meeting_uri
                   FROM t_meetings m
                   JOIN t_advisors a ON a.id = m.advisor_id
                   JOIN t_clients c ON c.id = m.client_id
                   WHERE m.id = %s""",
                (meeting_id,),
            )
            return cur.fetchone()
    except Exception:
        logger.exception("Could not look up advisor for meeting email")
        return None


def _send_advisor_meeting_notice(
    meeting_id: int,
    subject: str,
    intro: str,
    start: datetime,
    meeting_uri: str | None,
    kind: str,
) -> None:
    row = _advisor_meeting_details(meeting_id)
    if row is None or not row[0]:
        return
    (
        advisor_email,
        advisor_name,
        client_name,
        client_email,
        _saved_start,
        saved_uri,
    ) = row
    lines = [
        f"Hi {advisor_name},",
        "",
        intro,
        f"Client: {client_name} ({client_email})",
        f"When: {_format_start(start)}",
    ]
    if meeting_uri or saved_uri:
        lines.append(f"Google Meet link: {meeting_uri or saved_uri}")
    _send(advisor_email, subject, "\n".join(lines), kind)


def notify_advisor_booking(
    meeting_id: int, start: datetime, meeting_uri: str | None
) -> None:
    """Email the advisor after a client has booked a meeting."""
    _send_advisor_meeting_notice(
        meeting_id,
        "A client booked a meeting",
        "A client booked a meeting with you.",
        start,
        meeting_uri,
        "advisor booking notice",
    )


def notify_advisor_rescheduled(
    meeting_id: int, new_start: datetime, meeting_uri: str | None
) -> None:
    """Email the advisor after a client reschedules a meeting."""
    _send_advisor_meeting_notice(
        meeting_id,
        "A client rescheduled a meeting",
        "A client rescheduled their meeting with you.",
        new_start,
        meeting_uri,
        "advisor reschedule notice",
    )
