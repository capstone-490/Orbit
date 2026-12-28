# 50% or more AI-generated code
from __future__ import annotations

import asyncio
import json
import uuid
from dataclasses import dataclass
from typing import Any
from uuid import uuid7

from google.api_core.exceptions import GoogleAPICallError
from google.apps import meet_v2
from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from app.core.config import settings
from app.core.security.token_cipher import InvalidToken, decrypt_token, encrypt_token
from app.dependencies.authentication import AuthPrincipal
from app.domain.entities import ExternalCalendarConnection
from app.domain.enums import CalendarConnectionStatus, CalendarProvider
from app.domain.exceptions import (
    ExternalIntegrationError,
    IntegrationNotConfiguredError,
    IntegrationNotConnectedError,
)
from app.domain.structs import TimeWindow
from app.domain.uow import AbstractUnitOfWork
from app.observability.logging_config import get_logger

logger = get_logger("app.services.google_meet")

SCOPES = [
    "https://www.googleapis.com/auth/meetings.space.created",
    "https://www.googleapis.com/auth/calendar.app.created",
]
ORBIT_CALENDAR_NAME = "Orbit Meetings"


@dataclass(frozen=True, slots=True)
class GoogleMeetEventResult:
    external_calendar_id: str
    external_event_id: str
    meeting_url: str | None
    meeting_code: str | None
    calendar_link: str | None


@dataclass(frozen=True, slots=True)
class GoogleMeetSpaceResult:
    name: str
    meeting_uri: str | None
    meeting_code: str | None


@dataclass(frozen=True, slots=True)
class GoogleConnectionStatus:
    connected: bool
    status: CalendarConnectionStatus | None
    has_calendar: bool


class GoogleMeetService:
    def __init__(self, uow: AbstractUnitOfWork) -> None:
        self._uow = uow

    def build_authorization_url(self, *, redirect_uri: str) -> tuple[str, str, str]:
        flow = self._build_flow(redirect_uri=redirect_uri)
        auth_url, state = flow.authorization_url(
            access_type="offline",
            prompt="consent",
        )
        return auth_url, state, flow.code_verifier or ""

    async def complete_oauth_callback(
        self,
        principal: AuthPrincipal,
        *,
        code: str,
        state: str,
        code_verifier: str,
        redirect_uri: str,
    ) -> None:
        flow = self._build_flow(
            redirect_uri=redirect_uri,
            state=state,
            code_verifier=code_verifier,
        )
        try:
            await asyncio.to_thread(flow.fetch_token, code=code)
            credentials = flow.credentials
            if not isinstance(credentials, Credentials):
                raise ExternalIntegrationError(
                    "Google returned an unsupported credential type."
                )
        except ExternalIntegrationError:
            raise
        except Exception as exc:
            logger.exception("Google OAuth token exchange failed")
            raise ExternalIntegrationError("Google authorization failed.") from exc

        await self._save_credentials(principal, credentials)

    async def get_status(self, principal: AuthPrincipal) -> GoogleConnectionStatus:
        conn = await self._load_connection(principal)
        if conn is None or conn.status != CalendarConnectionStatus.ACTIVE:
            return GoogleConnectionStatus(
                connected=False,
                status=conn.status if conn else None,
                has_calendar=False,
            )
        creds = self._decrypt_credentials(conn.credentials_ciphertext)
        return GoogleConnectionStatus(
            connected=creds is not None,
            status=conn.status
            if creds is not None
            else CalendarConnectionStatus.NEEDS_RECONNECT,
            has_calendar=conn.external_calendar_id is not None,
        )

    async def disconnect(self, principal: AuthPrincipal) -> None:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            await uow.calendar_connections.delete_by_advisor(
                principal.organization_id,
                principal.membership_id,
                CalendarProvider.GOOGLE,
            )
            await uow.commit()

    async def create_space(self, principal: AuthPrincipal) -> GoogleMeetSpaceResult:
        creds, _ = await self._get_valid_credentials(principal)

        def _call() -> GoogleMeetSpaceResult:
            client = meet_v2.SpacesServiceClient(credentials=creds)
            space = client.create_space(request=meet_v2.CreateSpaceRequest())
            return GoogleMeetSpaceResult(
                name=space.name,
                meeting_uri=space.meeting_uri,
                meeting_code=space.meeting_code,
            )

        try:
            return await asyncio.to_thread(_call)
        except GoogleAPICallError as exc:
            logger.exception("Google Meet space creation failed")
            raise ExternalIntegrationError(
                "Could not create Google Meet space."
            ) from exc

    async def schedule_calendar_event(
        self,
        principal: AuthPrincipal,
        *,
        title: str,
        window: TimeWindow,
        attendee_email: str | None = None,
        attendee_name: str | None = None,
        description: str | None = None,
    ) -> GoogleMeetEventResult:
        creds, calendar_id = await self._get_valid_credentials(principal)
        event_body: dict[str, Any] = {
            "summary": title,
            "start": {"dateTime": window.start_at.isoformat()},
            "end": {"dateTime": window.end_at.isoformat()},
            "conferenceData": {
                "createRequest": {
                    "requestId": str(uuid.uuid4()),
                    "conferenceSolutionKey": {"type": "hangoutsMeet"},
                }
            },
        }
        if attendee_email:
            attendee: dict[str, str] = {"email": attendee_email}
            if attendee_name:
                attendee["displayName"] = attendee_name
            event_body["attendees"] = [attendee]
        if description:
            event_body["description"] = description

        def _create_event_sync(
            existing_calendar_id: str | None,
        ) -> tuple[str, dict, bool]:
            calendar = build("calendar", "v3", credentials=creds, cache_discovery=False)
            created_new_calendar = False
            cal_id = existing_calendar_id
            if cal_id is None:
                cal_id = (
                    calendar.calendars()
                    .insert(body={"summary": ORBIT_CALENDAR_NAME})
                    .execute()["id"]
                )
                created_new_calendar = True

            try:
                event = (
                    calendar.events()
                    .insert(
                        calendarId=cal_id,
                        body=event_body,
                        conferenceDataVersion=1,
                        sendUpdates="all",
                    )
                    .execute()
                )
            except HttpError as err:
                if err.resp.status != 404:
                    raise
                cal_id = (
                    calendar.calendars()
                    .insert(body={"summary": ORBIT_CALENDAR_NAME})
                    .execute()["id"]
                )
                created_new_calendar = True
                event = (
                    calendar.events()
                    .insert(
                        calendarId=cal_id,
                        body=event_body,
                        conferenceDataVersion=1,
                        sendUpdates="all",
                    )
                    .execute()
                )
            return cal_id, event, created_new_calendar

        try:
            cal_id, event, created_new_cal = await asyncio.to_thread(
                _create_event_sync, calendar_id
            )
        except HttpError as exc:
            logger.exception("Google Calendar meeting creation failed")
            raise ExternalIntegrationError(
                "Could not create Google Meet meeting."
            ) from exc

        if created_new_cal:
            async with self._uow as uow:
                await uow.set_tenant_context(
                    principal.organization_id,
                    actor_id=principal.actor_id,
                    actor_type=principal.actor_type,
                )
                await uow.calendar_connections.update_calendar_id(
                    principal.organization_id,
                    principal.membership_id,
                    CalendarProvider.GOOGLE,
                    cal_id,
                )
                await uow.commit()

        return GoogleMeetEventResult(
            external_calendar_id=cal_id,
            external_event_id=str(event["id"]),
            meeting_url=event.get("hangoutLink"),
            meeting_code=event.get("conferenceData", {}).get("conferenceId"),
            calendar_link=event.get("htmlLink"),
        )

    async def update_calendar_event(
        self,
        principal: AuthPrincipal,
        *,
        external_calendar_id: str,
        external_event_id: str,
        window: TimeWindow,
    ) -> None:
        creds, _ = await self._get_valid_credentials(principal)

        def _patch_sync() -> None:
            calendar = build("calendar", "v3", credentials=creds, cache_discovery=False)
            calendar.events().patch(
                calendarId=external_calendar_id,
                eventId=external_event_id,
                body={
                    "start": {"dateTime": window.start_at.isoformat()},
                    "end": {"dateTime": window.end_at.isoformat()},
                },
                sendUpdates="all",
            ).execute()

        try:
            await asyncio.to_thread(_patch_sync)
        except HttpError as exc:
            if exc.resp.status in (404, 410):
                logger.warning(
                    "Google Calendar event %s already removed", external_event_id
                )
                return
            logger.exception("Google Calendar event update failed")
            raise ExternalIntegrationError(
                "Could not update Google Calendar event."
            ) from exc

    async def delete_calendar_event(
        self,
        principal: AuthPrincipal,
        *,
        external_calendar_id: str,
        external_event_id: str,
    ) -> None:
        creds, _ = await self._get_valid_credentials(principal)

        def _delete_sync() -> None:
            calendar = build("calendar", "v3", credentials=creds, cache_discovery=False)
            calendar.events().delete(
                calendarId=external_calendar_id,
                eventId=external_event_id,
                sendUpdates="all",
            ).execute()

        try:
            await asyncio.to_thread(_delete_sync)
        except HttpError as exc:
            if exc.resp.status in (404, 410):
                return
            logger.exception("Google Calendar event deletion failed")
            raise ExternalIntegrationError(
                "Could not delete Google Calendar event."
            ) from exc

    async def _mark_needs_reconnect(self, principal: AuthPrincipal) -> None:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            await uow.calendar_connections.update_status(
                principal.organization_id,
                principal.membership_id,
                CalendarProvider.GOOGLE,
                CalendarConnectionStatus.NEEDS_RECONNECT,
            )
            await uow.commit()

    async def _load_connection(
        self, principal: AuthPrincipal
    ) -> ExternalCalendarConnection | None:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            return await uow.calendar_connections.get_by_advisor(
                principal.organization_id,
                principal.membership_id,
                CalendarProvider.GOOGLE,
            )

    async def _save_credentials(
        self, principal: AuthPrincipal, creds: Credentials
    ) -> None:
        conn = ExternalCalendarConnection(
            id=uuid7(),
            organization_id=principal.organization_id,
            advisor_membership_id=principal.membership_id,
            provider=CalendarProvider.GOOGLE,
            credentials_ciphertext=encrypt_token(creds.to_json()),
            status=CalendarConnectionStatus.ACTIVE,
        )
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            await uow.calendar_connections.upsert(conn)
            await uow.commit()

    async def _get_valid_credentials(
        self, principal: AuthPrincipal
    ) -> tuple[Credentials, str | None]:
        conn = await self._load_connection(principal)
        if conn is None:
            raise IntegrationNotConnectedError("Google account not connected.")
        if conn.status != CalendarConnectionStatus.ACTIVE:
            raise IntegrationNotConnectedError("Google account must be reconnected.")
        creds = self._decrypt_credentials(conn.credentials_ciphertext)
        if creds is None:
            await self._mark_needs_reconnect(principal)
            raise IntegrationNotConnectedError("Google account must be reconnected.")
        if not creds.valid:
            try:
                await asyncio.to_thread(creds.refresh, GoogleRequest())
            except RefreshError as exc:
                await self._mark_needs_reconnect(principal)
                raise IntegrationNotConnectedError(
                    "Google account must be reconnected."
                ) from exc
            await self._save_credentials(principal, creds)
        return creds, conn.external_calendar_id

    @staticmethod
    def _decrypt_credentials(ciphertext: str) -> Credentials | None:
        try:
            info = json.loads(decrypt_token(ciphertext))
        except InvalidToken:
            logger.warning("Stored Google credentials could not be decrypted")
            return None
        return Credentials.from_authorized_user_info(info, SCOPES)

    @staticmethod
    def _build_flow(
        *,
        redirect_uri: str,
        state: str | None = None,
        code_verifier: str | None = None,
    ) -> Flow:
        try:
            flow = Flow.from_client_secrets_file(
                settings.GOOGLE_CLIENT_SECRETS_FILE,
                scopes=SCOPES,
                state=state,
                code_verifier=code_verifier or None,
                autogenerate_code_verifier=code_verifier is None,
            )
        except FileNotFoundError as exc:
            raise IntegrationNotConfiguredError(
                "Google integration is not configured."
            ) from exc
        flow.redirect_uri = redirect_uri
        return flow
