# Below 50% AI-generated
import hashlib
import json
import os
import secrets
import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Cookie, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from google.api_core.exceptions import GoogleAPICallError
from google.apps import meet_v2
from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from psycopg.errors import UniqueViolation
from pydantic import AwareDatetime, BaseModel, EmailStr, Field

from app.api.versions import APIVersion, api_prefix
from app.auth import get_current_advisor
from app.core.config import settings
from app.core.security.token_cipher import InvalidToken, decrypt_token, encrypt_token
from app.dependencies.db import get_connection
from app.observability.logging_config import get_logger
from app.services.booking_emails import (
    notify_advisor_booking,
    notify_advisor_rescheduled,
    notify_client_rescheduled,
    send_booking_confirmation,
)

logger = get_logger("google_meet_integration")

# If modifying these scopes, every advisor must reconnect their Google account.
SCOPES = [
    "https://www.googleapis.com/auth/meetings.space.created",
    # Scheduled meetings are Calendar events with a Meet link attached. This
    # scope only covers calendars Orbit creates, so meetings go on a dedicated
    # secondary calendar and Orbit never sees the advisor's other events.
    "https://www.googleapis.com/auth/calendar.app.created",
]

OAUTH_STATE_COOKIE = "google_oauth_state"
OAUTH_STATE_MAX_AGE = 600

ORBIT_CALENDAR_NAME = "Orbit Meetings"

router = APIRouter(
    prefix="/google-meet-integration",
    tags=["Google Meet Integration"],
    dependencies=[Depends(get_current_advisor)],
)
OAUTH_STATE_COOKIE_PATH = f"{api_prefix(APIVersion.V1)}{router.prefix}"

# Routes for users who aren't advisors; no Orbit login required.
public_router = APIRouter(
    prefix="/google-meet-integration",
    tags=["Google Meet Integration"],
)


class MeetingCreate(BaseModel):
    client_id: int = Field(gt=0)
    title: str = Field(default="Meeting", min_length=1, max_length=200)
    # Must include a UTC offset, e.g. 2026-11-10T14:00:00-05:00
    start: AwareDatetime
    duration_minutes: int = Field(default=60, ge=1, le=24 * 60)


class BookingCreate(BaseModel):
    # The user is invited to the meeting at this email
    email: EmailStr
    # name and phone_number are required to create a client record
    name: str = Field(min_length=1, max_length=200)
    phone_number: str = Field(min_length=1, max_length=32)
    title: str = Field(default="Meeting", min_length=1, max_length=200)
    # Must include a UTC offset, e.g. 2026-11-10T14:00:00-05:00
    start: AwareDatetime
    duration_minutes: int = Field(default=60, ge=1, le=24 * 60)
    # Shown to the advisor in the calendar event's description
    notes: str | None = Field(default=None, max_length=2000)


class PublicRescheduleRequest(BaseModel):
    new_start: AwareDatetime


BOOKING_TIME_ZONE = ZoneInfo("America/New_York")
BOOKING_SLOT_LABELS = (
    "09:30 AM",
    "10:30 AM",
    "11:15 AM",
    "01:30 PM",
    "02:45 PM",
    "04:00 PM",
)


@router.get("/authorize")
def authorize():
    flow = _build_flow()

    authorization_url, state = flow.authorization_url(
        # Offline access returns a refresh token so we can create meetings later
        # without re-prompting; prompt=consent guarantees one on reconnect too.
        access_type="offline",
        prompt="consent",
    )

    response = RedirectResponse(authorization_url)
    # The callback needs the state (CSRF check) and the PKCE code verifier
    # generated for this flow.
    response.set_cookie(
        key=OAUTH_STATE_COOKIE,
        value=f"{state}:{flow.code_verifier}",
        max_age=OAUTH_STATE_MAX_AGE,
        httponly=True,
        secure=os.environ.get("COOKIE_SECURE", "false").lower() == "true",
        samesite="lax",
        path=OAUTH_STATE_COOKIE_PATH,
    )
    return response


@router.get("/oauth2callback")
def oauth2callback(
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    oauth_state: str = Cookie(default="", alias=OAUTH_STATE_COOKIE),
    advisor: dict[str, int] = Depends(get_current_advisor),
):
    stored_state, _, code_verifier = oauth_state.partition(":")

    if error == "access_denied":
        # The advisor cancelled on the consent screen
        raise HTTPException(status_code=403, detail="Google authorization denied.")
    if error:
        raise HTTPException(status_code=400, detail="Google authorization failed.")
    if not code or not state or not stored_state or state != stored_state:
        raise HTTPException(status_code=400, detail="Invalid OAuth state.")

    flow = _build_flow(state=state, code_verifier=code_verifier)
    try:
        flow.fetch_token(code=code)
    except Exception:
        # Usually an expired or already-used authorization code
        logger.exception("Google OAuth token exchange failed")
        raise HTTPException(
            status_code=400, detail="Google authorization failed."
        ) from None

    _save_credentials(advisor["id"], flow.credentials)

    # Redirect so the one-time code leaves the address bar and a refresh
    # doesn't try to exchange it again.
    response = RedirectResponse(
        f"{api_prefix(APIVersion.V1)}{router.url_path_for('authorized')}",
        status_code=303,
    )
    response.delete_cookie(OAUTH_STATE_COOKIE, path=OAUTH_STATE_COOKIE_PATH)
    return response


@router.get("/authorized")
def authorized():
    return {"message": "Google authorization has been given."}


@router.get("/status")
def connection_status(advisor: dict[str, int] = Depends(get_current_advisor)):
    return {"connected": _load_credentials(advisor["id"]) is not None}


@router.post("/spaces", status_code=201)
def create_space(advisor: dict[str, int] = Depends(get_current_advisor)):
    creds = _get_valid_credentials(advisor["id"])

    try:
        client = meet_v2.SpacesServiceClient(credentials=creds)
        space = client.create_space(request=meet_v2.CreateSpaceRequest())
    except GoogleAPICallError:
        logger.exception("Google Meet space creation failed")
        raise HTTPException(
            status_code=502, detail="Could not create Google Meet space."
        ) from None

    return {
        "name": space.name,
        "meeting_uri": space.meeting_uri,
        "meeting_code": space.meeting_code,
    }


@router.post("/meetings", status_code=201)
def create_meeting(
    meeting: MeetingCreate, advisor: dict[str, int] = Depends(get_current_advisor)
):
    creds = _get_valid_credentials(advisor["id"])
    event_body = _build_event_body(
        meeting.title, meeting.start, meeting.duration_minutes
    )

    meeting_id, event = _schedule_calendar_event(
        creds,
        advisor["id"],
        meeting.client_id,
        meeting.start,
        meeting.duration_minutes,
        event_body,
    )

    return {
        "meeting_id": meeting_id,
        "client_id": meeting.client_id,
        "event_id": event["id"],
        "title": event.get("summary"),
        "start": event["start"]["dateTime"],
        "end": event["end"]["dateTime"],
        "meeting_uri": event.get("hangoutLink"),
        "meeting_code": _meeting_code(event),
        "calendar_link": event.get("htmlLink"),
    }


@public_router.get("/advisors")
def list_bookable_advisors():
    # Only advisors who connected Google can be booked. Returns just the id and
    # username; advisors' emails are never exposed publicly.
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
                SELECT a.id, a.username
                FROM t_advisors a
                JOIN google_oauth_credentials g ON g.advisor_id = a.id
                ORDER BY a.username, a.id
                """
        )
        rows = cur.fetchall()

    return [{"id": row[0], "username": row[1]} for row in rows]


@public_router.post("/book/{advisor_id}", status_code=201)
def book_meeting(advisor_id: int, booking: BookingCreate):
    if booking.start <= datetime.now(UTC):
        raise HTTPException(status_code=422, detail="Meeting must be in the future.")

    try:
        creds = _get_valid_credentials(advisor_id)
    except HTTPException:
        # Unknown advisor, or one whose Google account isn't connected
        raise HTTPException(
            status_code=404, detail="Advisor is not accepting bookings."
        ) from None

    client_id = _get_or_create_booking_client(advisor_id, booking)
    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    manage_url = f"{settings.FRONTEND_URL.rstrip('/')}/manage-booking/{raw_token}"
    description = "\n\nManage or reschedule this meeting: " + manage_url
    if booking.notes:
        description = booking.notes + description
    event_body = _build_event_body(
        booking.title,
        booking.start,
        booking.duration_minutes,
        attendees=[{"email": booking.email, "displayName": booking.name}],
        description=description,
    )

    meeting_id, event = _schedule_calendar_event(
        creds,
        advisor_id,
        client_id,
        booking.start,
        booking.duration_minutes,
        event_body,
        token_hash,
    )
    meeting_uri = event.get("hangoutLink")
    if not meeting_uri and event.get("id"):
        meeting_uri = _get_calendar_event_meeting_uri(advisor_id, event["id"])
        if meeting_uri:
            with get_connection() as conn, conn.cursor() as cur:
                cur.execute(
                    "UPDATE t_meetings SET meeting_uri = %s WHERE id = %s",
                    (meeting_uri, meeting_id),
                )
                conn.commit()

    send_booking_confirmation(
        booking.email,
        booking.name,
        booking.start,
        meeting_uri,
        manage_url,
    )
    notify_advisor_booking(meeting_id, booking.start, meeting_uri)

    return {
        "meeting_id": meeting_id,
        "title": event.get("summary"),
        "start": event["start"]["dateTime"],
        "end": event["end"]["dateTime"],
        "meeting_uri": meeting_uri,
        "meeting_code": _meeting_code(event),
        "reschedule_token": raw_token,
    }


def _get_or_create_booking_client(advisor_id: int, booking: BookingCreate) -> int:
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT id, advisor_id FROM t_clients WHERE lower(email) = lower(%s)",
            (booking.email,),
        )
        row = cur.fetchone()
        if row is not None:
            if row[1] != advisor_id:
                # Deliberately vague: don't reveal who another advisor's clients are
                raise HTTPException(
                    status_code=409,
                    detail="This email can't be used to book with this advisor.",
                )
            return row[0]

        try:
            cur.execute(
                """
                    INSERT INTO t_clients (name, email, phone_number, advisor_id)
                    VALUES (%s, %s, %s, %s)
                    RETURNING id
                    """,
                (booking.name, booking.email, booking.phone_number, advisor_id),
            )
        except UniqueViolation:
            raise HTTPException(
                status_code=409,
                detail="This phone number can't be used to book with this advisor.",
            ) from None
        client_id = cur.fetchone()[0]
        conn.commit()

    return client_id


def _build_event_body(
    title: str,
    start: datetime,
    duration_minutes: int,
    attendees: list[dict] | None = None,
    description: str | None = None,
) -> dict:
    end = start + timedelta(minutes=duration_minutes)
    event_body: dict[str, Any] = {
        "summary": title,
        "start": {"dateTime": start.isoformat()},
        "end": {"dateTime": end.isoformat()},
        "conferenceData": {
            "createRequest": {
                # Unique per request so Google doesn't dedupe separate meetings
                "requestId": str(uuid.uuid4()),
                "conferenceSolutionKey": {"type": "hangoutsMeet"},
            }
        },
    }
    if attendees:
        event_body["attendees"] = attendees
    if description:
        event_body["description"] = description
    return event_body


def _meeting_code(event: dict) -> str | None:
    # The Meet code, e.g. abc-defg-hij
    return event.get("conferenceData", {}).get("conferenceId")


def _schedule_calendar_event(
    creds: Credentials,
    advisor_id: int,
    client_id: int,
    meeting_date: datetime,
    duration_minutes: int,
    event_body: dict,
    reschedule_token_hash: str | None = None,
) -> tuple[int, dict]:
    # One transaction covers the checks, the Google call and the insert. The
    # advisory lock (the same one reschedule uses) makes bookings for an advisor
    # run one at a time, so two clients can't both take the same slot.
    with get_connection() as conn, conn.cursor() as cur:
        # Check the client first so no Google event is created for a client that
        # isn't this advisor's.
        cur.execute(
            "SELECT 1 FROM t_clients WHERE id = %s AND advisor_id = %s",
            (client_id, advisor_id),
        )
        if cur.fetchone() is None:
            raise HTTPException(status_code=404, detail="Client not found.")

        cur.execute("SELECT pg_advisory_xact_lock(%s, %s)", (26, advisor_id))
        meeting_end = meeting_date + timedelta(minutes=duration_minutes)
        if _overlaps_scheduled_meeting(cur, advisor_id, meeting_date, meeting_end):
            raise HTTPException(status_code=409, detail="Time slot is unavailable.")

        meeting_id, event = _create_event_and_meeting(
            cur,
            creds,
            advisor_id,
            client_id,
            meeting_date,
            duration_minutes,
            event_body,
            reschedule_token_hash,
        )
        conn.commit()

    return meeting_id, event


def _overlaps_scheduled_meeting(
    cur, advisor_id: int, start: datetime, end: datetime
) -> bool:
    """Whether the advisor has a scheduled meeting overlapping [start, end)."""
    cur.execute(
        """
        SELECT EXISTS (
            SELECT 1 FROM t_meetings
            WHERE advisor_id = %s AND completion_status = 'Scheduled'
              AND meeting_date < %s
              AND meeting_date + duration_minutes * INTERVAL '1 minute' > %s
        )
        """,
        (advisor_id, end, start),
    )
    return bool(cur.fetchone()[0])


def _create_event_and_meeting(
    cur,
    creds: Credentials,
    advisor_id: int,
    client_id: int,
    meeting_date: datetime,
    duration_minutes: int,
    event_body: dict,
    reschedule_token_hash: str | None,
) -> tuple[int, dict]:
    try:
        calendar = build("calendar", "v3", credentials=creds, cache_discovery=False)
        calendar_id = _load_calendar_id(advisor_id)
        if calendar_id is None:
            calendar_id = _create_orbit_calendar(calendar, advisor_id)

        try:
            event = _insert_event(calendar, calendar_id, event_body)
        except HttpError as error:
            if error.resp.status != 404:
                raise
            # The advisor deleted the Orbit calendar in Google; make a new one.
            calendar_id = _create_orbit_calendar(calendar, advisor_id)
            event = _insert_event(calendar, calendar_id, event_body)
    except HttpError:
        logger.exception("Google Calendar meeting creation failed")
        raise HTTPException(
            status_code=502, detail="Could not create Google Meet meeting."
        ) from None

    # Only record the meeting in Orbit once Google has created it.
    cur.execute(
        """
            INSERT INTO t_meetings (
                advisor_id,
                client_id,
                meeting_date,
                meeting_uri,
                meeting_code,
                duration_minutes,
                google_event_id,
                reschedule_token_hash
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
        (
            advisor_id,
            client_id,
            meeting_date,
            event.get("hangoutLink"),
            _meeting_code(event),
            duration_minutes,
            event.get("id"),
            reschedule_token_hash,
        ),
    )
    meeting_id = cur.fetchone()[0]

    return meeting_id, event


def update_calendar_event_time(
    advisor_id: int, event_id: str, new_start: datetime, duration_minutes: int
) -> bool:
    """Patch the Orbit calendar event and notify its attendees."""
    calendar_id = _load_calendar_id(advisor_id)
    if not calendar_id:
        return False

    creds = _get_valid_credentials(advisor_id)
    new_start = new_start.astimezone(UTC)
    new_end = new_start + timedelta(minutes=duration_minutes)
    calendar = build("calendar", "v3", credentials=creds, cache_discovery=False)
    try:
        (
            calendar.events()
            .patch(
                calendarId=calendar_id,
                eventId=event_id,
                body={
                    "start": {"dateTime": new_start.isoformat()},
                    "end": {"dateTime": new_end.isoformat()},
                },
                sendUpdates="all",
            )
            .execute()
        )
    except HttpError as error:
        if error.resp.status in (404, 410):
            return False
        logger.exception("Google Calendar meeting update failed")
        raise HTTPException(
            status_code=502, detail="Could not update Google Calendar."
        ) from None
    return True


def _get_calendar_event_meeting_uri(advisor_id: int, event_id: str) -> str | None:
    calendar_id = _load_calendar_id(advisor_id)
    if not calendar_id:
        return None

    creds = _get_valid_credentials(advisor_id)
    calendar = build("calendar", "v3", credentials=creds, cache_discovery=False)
    try:
        event = (
            calendar.events().get(calendarId=calendar_id, eventId=event_id).execute()
        )
    except HttpError as error:
        if error.resp.status in (404, 410):
            return None
        logger.exception("Google Calendar meeting link lookup failed")
        raise HTTPException(
            status_code=502, detail="Could not retrieve the Google Meet link."
        ) from None

    meeting_uri = event.get("hangoutLink")
    if meeting_uri:
        return meeting_uri
    return next(
        (
            entry.get("uri")
            for entry in event.get("conferenceData", {}).get("entryPoints", [])
            if entry.get("entryPointType") == "video" and entry.get("uri")
        ),
        None,
    )


def _token_meeting(token: str):
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT m.id, m.advisor_id, m.meeting_date, m.duration_minutes,
                   m.completion_status, m.google_event_id, a.username,
                   m.meeting_uri
            FROM t_meetings m
            JOIN t_advisors a ON a.id = m.advisor_id
            WHERE m.reschedule_token_hash = %s
            """,
            (token_hash,),
        )
        meeting = cur.fetchone()
    if meeting is None or str(meeting[4]) != "Scheduled":
        raise HTTPException(status_code=404, detail="Booking not found.")
    return meeting


def _available_slot_labels(
    advisor_id: int,
    selected_date: date,
    duration_minutes: int,
    exclude_meeting_id: int | None = None,
) -> list[str]:
    available = []
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT meeting_date, duration_minutes
            FROM t_meetings
            WHERE advisor_id = %s AND completion_status = 'Scheduled'
              AND (CAST(%s AS BIGINT) IS NULL OR id <> CAST(%s AS BIGINT))
              AND meeting_date < %s
              AND meeting_date + duration_minutes * INTERVAL '1 minute' > %s
            """,
            (
                advisor_id,
                exclude_meeting_id,
                exclude_meeting_id,
                datetime.combine(
                    selected_date + timedelta(days=1), time.min, BOOKING_TIME_ZONE
                ).astimezone(UTC),
                datetime.combine(selected_date, time.min, BOOKING_TIME_ZONE).astimezone(
                    UTC
                ),
            ),
        )
        busy = cur.fetchall()
    for label in BOOKING_SLOT_LABELS:
        walltime = datetime.strptime(label, "%I:%M %p").time()
        start = datetime.combine(selected_date, walltime, BOOKING_TIME_ZONE)
        end = start + timedelta(minutes=duration_minutes)
        if start <= datetime.now(BOOKING_TIME_ZONE):
            continue
        if not any(
            start.astimezone(UTC) < busy_start + timedelta(minutes=busy_duration)
            and end.astimezone(UTC) > busy_start
            for busy_start, busy_duration in busy
        ):
            available.append(label)
    return available


@public_router.get("/availability/{advisor_id}")
def get_booking_availability(
    advisor_id: int,
    selected_date: date,
    duration_minutes: int = Query(default=45, ge=15, le=240),
):
    return _available_slot_labels(advisor_id, selected_date, duration_minutes)


@public_router.get("/manage/{token}")
def get_managed_booking(token: str):
    meeting = _token_meeting(token)
    meeting_uri = meeting[7]
    if not meeting_uri and meeting[5]:
        meeting_uri = _get_calendar_event_meeting_uri(meeting[1], meeting[5])
        if meeting_uri:
            with get_connection() as conn, conn.cursor() as cur:
                cur.execute(
                    "UPDATE t_meetings SET meeting_uri = %s WHERE id = %s",
                    (meeting_uri, meeting[0]),
                )
                conn.commit()
    return {
        "meeting_date": meeting[2],
        "advisor_name": meeting[6],
        "duration_minutes": meeting[3],
        "meeting_uri": meeting_uri,
    }


@public_router.get("/manage/{token}/availability")
def get_managed_booking_availability(token: str, selected_date: date):
    meeting = _token_meeting(token)
    return _available_slot_labels(meeting[1], selected_date, meeting[3])


@public_router.post("/manage/{token}/reschedule")
def reschedule_managed_booking(token: str, payload: PublicRescheduleRequest):
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    new_start = payload.new_start.astimezone(UTC)
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT advisor_id FROM t_meetings WHERE reschedule_token_hash = %s",
            (token_hash,),
        )
        owner = cur.fetchone()
        if owner is None:
            raise HTTPException(status_code=404, detail="Booking not found.")
        advisor_id = owner[0]
        cur.execute("SELECT pg_advisory_xact_lock(%s, %s)", (26, advisor_id))
        cur.execute(
            """SELECT m.id, m.advisor_id, m.meeting_date, m.duration_minutes,
                      m.completion_status, m.google_event_id, m.meeting_uri
               FROM t_meetings m WHERE m.reschedule_token_hash = %s FOR UPDATE""",
            (token_hash,),
        )
        meeting = cur.fetchone()
        if meeting is None or str(meeting[4]) != "Scheduled":
            raise HTTPException(status_code=404, detail="Booking not found.")
        (
            meeting_id,
            advisor_id,
            current_start,
            duration_minutes,
            _,
            event_id,
            meeting_uri,
        ) = meeting
        if current_start <= datetime.now(UTC):
            raise HTTPException(
                status_code=409, detail="Past meetings cannot be rescheduled."
            )
        if new_start <= datetime.now(UTC):
            raise HTTPException(
                status_code=422, detail="Meeting must be in the future."
            )
        local_start = new_start.astimezone(BOOKING_TIME_ZONE)
        label = local_start.strftime("%I:%M %p")
        if (
            label not in BOOKING_SLOT_LABELS
            or local_start.second
            or local_start.microsecond
        ):
            raise HTTPException(status_code=409, detail="Time slot is unavailable.")
        if label not in _available_slot_labels(
            advisor_id, local_start.date(), duration_minutes, meeting_id
        ):
            raise HTTPException(status_code=409, detail="Time slot is unavailable.")
        if event_id and not meeting_uri:
            meeting_uri = _get_calendar_event_meeting_uri(advisor_id, event_id)
        calendar_updated = False
        if event_id:
            calendar_updated = update_calendar_event_time(
                advisor_id, event_id, new_start, duration_minutes
            )
            if not meeting_uri:
                meeting_uri = _get_calendar_event_meeting_uri(advisor_id, event_id)
        cur.execute(
            """UPDATE t_meetings
               SET meeting_date = %s, meeting_uri = COALESCE(meeting_uri, %s),
                   updated_at = NOW()
               WHERE id = %s""",
            (new_start, meeting_uri, meeting_id),
        )
    manage_url = f"{settings.FRONTEND_URL.rstrip('/')}/manage-booking/{token}"
    notify_client_rescheduled(meeting_id, new_start, meeting_uri, manage_url)
    notify_advisor_rescheduled(meeting_id, new_start, meeting_uri)
    return {
        "meeting_date": new_start,
        "meeting_uri": meeting_uri,
        "notification_status": "calendar_updated"
        if calendar_updated
        else "no_calendar_event",
    }


def _insert_event(calendar, calendar_id: str, event_body: dict) -> dict:
    return (
        calendar.events()
        .insert(
            calendarId=calendar_id,
            body=event_body,
            conferenceDataVersion=1,
            # Email invites to any attendees (bookings add the user)
            sendUpdates="all",
        )
        .execute()
    )


def _create_orbit_calendar(calendar, advisor_id: int) -> str:
    created = (
        calendar.calendars().insert(body={"summary": ORBIT_CALENDAR_NAME}).execute()
    )

    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            "UPDATE google_oauth_credentials SET calendar_id = %s WHERE advisor_id = %s",
            (created["id"], advisor_id),
        )
        conn.commit()

    return created["id"]


def _load_calendar_id(advisor_id: int) -> str | None:
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT calendar_id FROM google_oauth_credentials WHERE advisor_id = %s",
            (advisor_id,),
        )
        row = cur.fetchone()

    return row[0] if row else None


def _get_valid_credentials(advisor_id: int) -> Credentials:
    creds = _load_credentials(advisor_id)
    if creds is None:
        raise HTTPException(status_code=409, detail="Google account not connected.")

    if not creds.valid:
        try:
            creds.refresh(GoogleRequest())
        except RefreshError:
            # Refresh token was revoked or expired; the advisor must reconnect.
            raise HTTPException(
                status_code=409, detail="Google account must be reconnected."
            ) from None
        _save_credentials(advisor_id, creds)

    return creds


def _build_flow(state: str | None = None, code_verifier: str | None = None) -> Flow:
    try:
        flow = Flow.from_client_secrets_file(
            settings.GOOGLE_CLIENT_SECRETS_FILE,
            scopes=SCOPES,
            state=state,
            code_verifier=code_verifier or None,
            autogenerate_code_verifier=code_verifier is None,
        )
    except FileNotFoundError:
        raise HTTPException(
            status_code=503, detail="Google integration is not configured."
        ) from None

    # Google redirects back to this backend's oauth2callback route. It must
    # exactly match an authorized redirect URI on the OAuth client in the Google
    # Cloud Console, and Google requires an absolute URI, hence the backend host.
    flow.redirect_uri = (
        f"{settings.api_url(APIVersion.V1)}{router.url_path_for('oauth2callback')}"
    )
    return flow


def _load_credentials(advisor_id: int) -> Credentials | None:
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT credentials FROM google_oauth_credentials WHERE advisor_id = %s",
            (advisor_id,),
        )
        row = cur.fetchone()

    if row is None:
        return None

    try:
        info = json.loads(decrypt_token(row[0]))
    except InvalidToken:
        # Encrypted with a different key (e.g. it was rotated); treat the
        # account as disconnected so the advisor reconnects and overwrites it.
        logger.warning("Stored Google credentials could not be decrypted")
        return None
    return Credentials.from_authorized_user_info(info, SCOPES)


def _save_credentials(advisor_id: int, creds: Credentials) -> None:
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
                INSERT INTO google_oauth_credentials (advisor_id, credentials)
                VALUES (%s, %s)
                ON CONFLICT (advisor_id) DO UPDATE
                SET credentials = EXCLUDED.credentials, updated_at = NOW()
                """,
            (advisor_id, encrypt_token(creds.to_json())),
        )
        conn.commit()
