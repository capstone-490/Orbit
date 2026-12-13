# Below 50% AI-generated
"""Client and advisor email notices for Orbit meeting bookings and reschedules."""

from __future__ import annotations

from datetime import UTC, datetime
from email.headerregistry import Address
from email.utils import parseaddr
from urllib.parse import quote, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.core.config import settings
from app.observability.logging_config import get_logger
from app.services.email import EmailAttachment, send_email

logger = get_logger(__name__)
DEFAULT_TIME_ZONE = ZoneInfo("America/Toronto")

_REMINDER_TEMPLATES = {
    "corporate_introduction": (
        "Corporate Introduction",
        "Meet your advisor, learn about the services and approach, and discuss your goals.",
        ("Questions about working together", "Your priorities for the meeting"),
    ),
    "investment_education": (
        "FC1 — Investment Education",
        "Review investment fundamentals, account types, time horizon, and risk tolerance.",
        ("Your investment questions", "Account statements, if readily available"),
    ),
    "tax_education": (
        "FC2 — Tax Education",
        "Discuss tax-efficient saving, registered accounts, and relevant deductions.",
        (
            "Your tax-planning questions",
            "The account types or tax topics you want to discuss",
        ),
    ),
    "insurance_education": (
        "FC3 — Insurance Education",
        "Review protection needs and learn about life, disability, and critical-illness coverage.",
        ("Your coverage questions", "Existing policy summaries, if readily available"),
    ),
    "financial_needs_analysis": (
        "Financial Needs Analysis",
        "Review cash flow, assets, liabilities, and financial goals.",
        (
            "Your short- and long-term goals",
            "A high-level view of income, expenses, and debts",
        ),
    ),
    "financial_plan": (
        "Financial Plan",
        "Walk through your personalized financial plan and discuss next steps.",
        ("Questions about the plan", "Any updated goals or financial information"),
    ),
    "advisor_scheduled_meeting": (
        "Meeting with your advisor",
        "Review the meeting agenda and prepare any questions you would like to discuss.",
        (
            "Your questions or topics for discussion",
            "Any documents your advisor specifically asked you to bring",
        ),
    ),
}
_DEFAULT_REMINDER_TEMPLATE = _REMINDER_TEMPLATES["advisor_scheduled_meeting"]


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


def _safe_meeting_url(value: str | None) -> str | None:
    if not value or "\r" in value or "\n" in value:
        return None
    try:
        parsed = urlsplit(value)
        if (
            parsed.scheme == "https"
            and parsed.hostname == "meet.google.com"
            and parsed.username is None
            and parsed.password is None
            and parsed.port in (None, 443)
        ):
            return value
    except ValueError:
        pass
    return None


def _escape_ical_text(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace("\r", "")
        .replace("\n", "\\n")
        .replace(",", "\\,")
        .replace(";", "\\;")
    )


def _fold_ical_line(line: str) -> str:
    folded: list[str] = []
    current = ""
    for character in line:
        if len((current + character).encode("utf-8")) > 75:
            folded.append(current)
            current = f" {character}"
        else:
            current += character
    folded.append(current)
    return "\r\n".join(folded)


def _build_calendar_invite(
    *,
    meeting_id: str,
    recipient_email: str,
    title: str,
    description: str,
    start: datetime,
    end: datetime,
    meeting_url: str | None,
    organizer_email: str,
    now: datetime | None = None,
) -> bytes:
    if start.utcoffset() is None or end.utcoffset() is None:
        raise ValueError("Meeting start and end must be timezone-aware.")

    start_utc = start.astimezone(UTC)
    end_utc = end.astimezone(UTC)
    stamp = now or datetime.now(UTC)
    if stamp.utcoffset() is None:
        raise ValueError("Calendar timestamp must be timezone-aware.")
    stamp = stamp.astimezone(UTC)
    attendee = ""
    try:
        safe_address = Address(addr_spec=recipient_email).addr_spec
        attendee = f"ATTENDEE;RSVP=TRUE:mailto:{quote(safe_address, safe='@.-+_')}"
    except ValueError:
        pass
    try:
        safe_organizer = Address(addr_spec=parseaddr(organizer_email)[1]).addr_spec
        organizer = f"ORGANIZER:mailto:{quote(safe_organizer, safe='@.-+_')}"
    except ValueError:
        organizer = ""

    lines = [
        "BEGIN:VCALENDAR",
        "PRODID:-//Orbit//Meeting Reminder//EN",
        "VERSION:2.0",
        "CALSCALE:GREGORIAN",
        "METHOD:REQUEST",
        "BEGIN:VEVENT",
        f"UID:{meeting_id}@orbit",
        f"DTSTAMP:{stamp.strftime('%Y%m%dT%H%M%SZ')}",
        f"DTSTART:{start_utc.strftime('%Y%m%dT%H%M%SZ')}",
        f"DTEND:{end_utc.strftime('%Y%m%dT%H%M%SZ')}",
        f"SUMMARY:{_escape_ical_text(title)}",
        f"DESCRIPTION:{_escape_ical_text(description)}",
        "STATUS:CONFIRMED",
    ]
    if organizer:
        lines.insert(8, organizer)
    if attendee:
        lines.append(attendee)
    if meeting_url:
        lines.extend([f"URL:{meeting_url}", f"LOCATION:{meeting_url}"])
    lines.extend(["END:VEVENT", "END:VCALENDAR", ""])
    return "\r\n".join(_fold_ical_line(line) for line in lines).encode("utf-8")


def _reminder_content(
    *,
    recipient_name: str | None,
    presentation_slug: str,
    start: datetime,
    timezone: str | None,
    meeting_url: str | None,
    meeting_title: str | None = None,
    meeting_description: str | None = None,
    meeting_mode: str | None = None,
) -> tuple[str, str, str, str | None]:
    template = _REMINDER_TEMPLATES.get(presentation_slug, _DEFAULT_REMINDER_TEMPLATE)

    template_title, template_overview, items_to_bring = template
    title = meeting_title or template_title
    overview = meeting_description or template_overview
    safe_url = (
        _safe_meeting_url(meeting_url) if meeting_mode in (None, "video") else None
    )
    greeting = (
        f"Hi {recipient_name.strip()},"
        if recipient_name and recipient_name.strip()
        else "Hello,"
    )
    lines = [
        greeting,
        "",
        f"This is a reminder about your {title} session.",
        f"When: {_format_start(start, timezone)}",
        "",
        "What we'll cover:",
        overview,
        "",
        "What to bring:",
        *(f"- {item}" for item in items_to_bring),
    ]
    if safe_url and meeting_mode in (None, "video"):
        lines.extend(["", f"Google Meet: {safe_url}"])
    elif meeting_mode == "phone":
        lines.extend(["", "Your advisor will call you at the scheduled time."])
    elif meeting_mode == "in_person":
        lines.extend(
            [
                "",
                "Your meeting is in person. Please confirm the location with your advisor.",
            ]
        )
    else:
        lines.extend(["", "Your advisor will share the meeting link separately."])
    lines.extend(
        [
            "",
            "For your privacy, don't email account numbers or sensitive documents.",
            "A calendar invite is attached.",
        ]
    )
    description = f"What we'll cover: {overview}\nWhat to bring: " + "; ".join(
        items_to_bring
    )
    if safe_url:
        description += f"\nGoogle Meet: {safe_url}"
    return f"Reminder: {title}", "\n".join(lines), description, safe_url


def send_meeting_reminder(
    *,
    to: str,
    recipient_name: str | None,
    presentation_slug: str,
    meeting_id: str,
    start: datetime,
    end: datetime,
    timezone: str | None,
    meeting_url: str | None,
    meeting_title: str | None = None,
    meeting_description: str | None = None,
    meeting_mode: str | None = None,
) -> bool:
    subject, body, description, safe_url = _reminder_content(
        recipient_name=recipient_name,
        presentation_slug=presentation_slug,
        start=start,
        timezone=timezone,
        meeting_url=meeting_url,
        meeting_title=meeting_title,
        meeting_description=meeting_description,
        meeting_mode=meeting_mode,
    )
    template = _REMINDER_TEMPLATES.get(presentation_slug, _DEFAULT_REMINDER_TEMPLATE)
    title = meeting_title or template[0]
    sender = (
        settings.RESEND_FROM_EMAIL if settings.RESEND_API_KEY else settings.SMTP_FROM
    )
    organizer_email = parseaddr(sender)[1] or "no-reply@orbit.local"
    attachment = EmailAttachment(
        filename="meeting.ics",
        content=_build_calendar_invite(
            meeting_id=meeting_id,
            recipient_email=to,
            title=title,
            description=description,
            start=start,
            end=end,
            meeting_url=safe_url,
            organizer_email=organizer_email,
        ),
        content_type="text/calendar; method=REQUEST; charset=UTF-8",
    )
    return send_email(
        to,
        subject,
        body,
        attachments=(attachment,),
        fallback_on_provider_error=False,
    )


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
