# 50% or more AI-generated code
from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid7

from app.dependencies.authentication import AuthPrincipal
from app.domain.authorization import AbstractAuthorizer, PrimaryAdvisorAuthorizer
from app.domain.entities import AuthzTupleSpec, Meeting, Note
from app.domain.enums import MeetingCompletionStatus, MeetingMode
from app.domain.exceptions import (
    ExternalIntegrationError,
    IntegrationNotConfiguredError,
    IntegrationNotConnectedError,
    ValidationDomainError,
)
from app.domain.structs import MeetingListItem, TimeWindow
from app.domain.uow import AbstractUnitOfWork
from app.observability.logging_config import get_logger
from app.services.google_meet import GoogleMeetService

_GOOGLE_SYNC_ERRORS = (
    ExternalIntegrationError,
    IntegrationNotConnectedError,
    IntegrationNotConfiguredError,
    OSError,
)
logger = get_logger("app.services.meetings")


class MeetingService:
    def __init__(
        self,
        uow: AbstractUnitOfWork,
        authorizer: AbstractAuthorizer | None = None,
        google_meet: GoogleMeetService | None = None,
    ) -> None:
        self._uow = uow
        self._authorizer = authorizer or PrimaryAdvisorAuthorizer()
        self._google_meet = google_meet

    async def list_meetings(
        self,
        principal: AuthPrincipal,
        *,
        client_id: UUID | None = None,
        completion_status: MeetingCompletionStatus | None = None,
        start_after: datetime | None = None,
        end_before: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[MeetingListItem]:
        if start_after is not None and start_after.tzinfo is None:
            raise ValidationDomainError("start_after must include a timezone offset.")
        if end_before is not None and end_before.tzinfo is None:
            raise ValidationDomainError("end_before must include a timezone offset.")
        if (
            start_after is not None
            and end_before is not None
            and end_before <= start_after
        ):
            raise ValidationDomainError(
                "end_before must be strictly after start_after."
            )
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            if client_id is not None:
                client = await uow.clients.get_by_id(
                    principal.organization_id,
                    principal.subscription_id,
                    client_id,
                    advisor_membership_id=principal.membership_id,
                )
                await self._authorizer.require_client_access(
                    actor_membership_id=principal.membership_id,
                    organization_id=principal.organization_id,
                    client=client,
                    relation="can_view",
                )
            meetings = await uow.meetings.list_for_advisor(
                principal.organization_id,
                principal.subscription_id,
                principal.membership_id,
                client_id=client_id,
                completion_status=completion_status,
                start_after=start_after,
                end_before=end_before,
                limit=limit,
                offset=offset,
            )
            return [
                replace(
                    item,
                    linked_tasks=tuple(
                        await uow.tasks.list_for_meeting(
                            principal.organization_id,
                            principal.subscription_id,
                            principal.membership_id,
                            item.meeting.id,
                        )
                    ),
                )
                for item in meetings
            ]

    async def get_meeting(
        self, principal: AuthPrincipal, *, meeting_id: UUID
    ) -> Meeting:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            meeting = await uow.meetings.get_by_id(
                principal.organization_id, principal.subscription_id, meeting_id
            )
            return await self._authorizer.require_meeting_access(
                actor_membership_id=principal.membership_id,
                organization_id=principal.organization_id,
                meeting=meeting,
                relation="can_view",
            )

    async def get_briefing_notes(
        self, principal: AuthPrincipal, *, meeting_id: UUID
    ) -> list[Note]:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            fetched = await uow.meetings.get_by_id(
                principal.organization_id,
                principal.subscription_id,
                meeting_id,
                advisor_membership_id=principal.membership_id,
            )
            meeting = await self._authorizer.require_meeting_access(
                actor_membership_id=principal.membership_id,
                organization_id=principal.organization_id,
                meeting=fetched,
                relation="can_view",
            )
            if meeting.client_id is None:
                return []
            return await uow.notes.list_by_client(
                principal.organization_id,
                principal.subscription_id,
                meeting.client_id,
                advisor_membership_id=principal.membership_id,
            )

    async def create_meeting(
        self,
        principal: AuthPrincipal,
        *,
        title: str,
        scheduled_window: TimeWindow,
        client_id: UUID | None = None,
        meeting_mode: MeetingMode = MeetingMode.VIDEO,
        category: str | None = None,
        agenda: str | None = None,
        location_or_platform: str | None = None,
        is_busy: bool = True,
        create_google_meet: bool = False,
    ) -> Meeting:
        client_email: str | None = None
        client_name: str | None = None
        if client_id is not None:
            async with self._uow as uow:
                await uow.set_tenant_context(
                    principal.organization_id,
                    actor_id=principal.actor_id,
                    actor_type=principal.actor_type,
                )
                fetched_client = await uow.clients.get_by_id(
                    principal.organization_id, principal.subscription_id, client_id
                )
                client = await self._authorizer.require_client_access(
                    actor_membership_id=principal.membership_id,
                    organization_id=principal.organization_id,
                    client=fetched_client,
                    relation="can_create",
                )
                client_email = client.email
                client_name = client.display_name

        meeting_url: str | None = None
        meeting_code: str | None = None
        ext_cal_id: str | None = None
        ext_event_id: str | None = None
        if create_google_meet:
            if self._google_meet is None:
                raise ValidationDomainError("Google Meet service is unavailable.")
            event = await self._google_meet.schedule_calendar_event(
                principal,
                title=title,
                window=scheduled_window,
                attendee_email=client_email,
                attendee_name=client_name,
                description=agenda,
            )
            meeting_url = event.meeting_url
            meeting_code = event.meeting_code
            ext_cal_id = event.external_calendar_id
            ext_event_id = event.external_event_id
            location_or_platform = location_or_platform or "Google Meet"

        meeting = Meeting(
            id=uuid7(),
            organization_id=principal.organization_id,
            subscription_id=principal.subscription_id,
            advisor_membership_id=principal.membership_id,
            organizer_membership_id=principal.membership_id,
            client_id=client_id,
            title=title,
            category=category,
            agenda=agenda,
            meeting_mode=meeting_mode,
            location_or_platform=location_or_platform,
            meeting_url=meeting_url,
            meeting_code=meeting_code,
            external_calendar_id=ext_cal_id,
            external_event_id=ext_event_id,
            is_busy=is_busy,
            scheduled_window=scheduled_window,
            completion_status=MeetingCompletionStatus.SCHEDULED,
        )
        try:
            async with self._uow as uow:
                await uow.set_tenant_context(
                    principal.organization_id,
                    actor_id=principal.actor_id,
                    actor_type=principal.actor_type,
                )
                await uow.meetings.add(meeting)
                await uow.outbox.enqueue_tuple_upserts(
                    organization_id=principal.organization_id,
                    aggregate_type="meeting",
                    aggregate_id=meeting.id,
                    tuples=self._meeting_tuples(meeting),
                )
                await uow.commit()
                return meeting
        except Exception:
            if self._google_meet is not None and ext_cal_id and ext_event_id:
                try:
                    await self._google_meet.delete_calendar_event(
                        principal,
                        external_calendar_id=ext_cal_id,
                        external_event_id=ext_event_id,
                    )
                except _GOOGLE_SYNC_ERRORS:
                    logger.warning(
                        "Failed to clean up orphaned Google Calendar event %s after DB error",
                        ext_event_id,
                    )
            raise

    async def reschedule_meeting(
        self,
        principal: AuthPrincipal,
        *,
        meeting_id: UUID,
        new_window: TimeWindow,
        now: datetime,
    ) -> Meeting:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            fetched = await uow.meetings.get_by_id(
                principal.organization_id,
                principal.subscription_id,
                meeting_id,
                for_update=True,
            )
            meeting = await self._authorizer.require_meeting_access(
                actor_membership_id=principal.membership_id,
                organization_id=principal.organization_id,
                meeting=fetched,
                relation="can_edit",
            )
            meeting.reschedule(new_window=new_window, now=now)
            await uow.meetings.save(meeting)
            await uow.bookings.sync_from_internal_meeting_reschedule(
                organization_id=principal.organization_id,
                subscription_id=principal.subscription_id,
                internal_meeting_id=meeting.id,
                new_slot=new_window,
            )
            await uow.commit()

        if (
            self._google_meet is not None
            and meeting.external_calendar_id
            and meeting.external_event_id
        ):
            try:
                await self._google_meet.update_calendar_event(
                    principal,
                    external_calendar_id=meeting.external_calendar_id,
                    external_event_id=meeting.external_event_id,
                    window=new_window,
                )
            except _GOOGLE_SYNC_ERRORS:
                logger.warning(
                    "Failed to sync rescheduled Google event %s",
                    meeting.external_event_id,
                )
        return meeting

    async def update_completion_status(
        self,
        principal: AuthPrincipal,
        *,
        meeting_id: UUID,
        completion_status: MeetingCompletionStatus,
        now: datetime | None = None,
    ) -> Meeting:
        effective_now = now or datetime.now(UTC)
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            fetched = await uow.meetings.get_by_id(
                principal.organization_id,
                principal.subscription_id,
                meeting_id,
                for_update=True,
            )
            meeting = await self._authorizer.require_meeting_access(
                actor_membership_id=principal.membership_id,
                organization_id=principal.organization_id,
                meeting=fetched,
                relation="can_edit",
            )
            if completion_status == MeetingCompletionStatus.CANCELLED:
                meeting.cancel()
            else:
                meeting.completion_status = completion_status
            meeting.__post_init__()
            await uow.meetings.save(meeting)
            if completion_status == MeetingCompletionStatus.CANCELLED:
                await uow.tasks.clear_meeting_link(
                    principal.organization_id,
                    principal.subscription_id,
                    principal.membership_id,
                    meeting.id,
                )
                await uow.bookings.cancel_by_internal_meeting(
                    organization_id=principal.organization_id,
                    subscription_id=principal.subscription_id,
                    internal_meeting_id=meeting.id,
                    now=effective_now,
                )
            await uow.commit()

        if (
            completion_status == MeetingCompletionStatus.CANCELLED
            and self._google_meet is not None
            and meeting.external_calendar_id
            and meeting.external_event_id
        ):
            try:
                await self._google_meet.delete_calendar_event(
                    principal,
                    external_calendar_id=meeting.external_calendar_id,
                    external_event_id=meeting.external_event_id,
                )
            except _GOOGLE_SYNC_ERRORS:
                logger.warning(
                    "Failed to delete cancelled Google event %s",
                    meeting.external_event_id,
                )
        return meeting

    async def delete_meeting(
        self, principal: AuthPrincipal, *, meeting_id: UUID, now: datetime
    ) -> None:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            fetched = await uow.meetings.get_by_id(
                principal.organization_id,
                principal.subscription_id,
                meeting_id,
                for_update=True,
            )
            meeting = await self._authorizer.require_meeting_access(
                actor_membership_id=principal.membership_id,
                organization_id=principal.organization_id,
                meeting=fetched,
                relation="can_delete",
            )
            meeting.soft_delete(now=now)
            await uow.meetings.save(meeting)
            await uow.bookings.cancel_by_internal_meeting(
                organization_id=principal.organization_id,
                subscription_id=principal.subscription_id,
                internal_meeting_id=meeting.id,
                now=now,
                reason="Meeting deleted by advisor",
            )
            await uow.outbox.enqueue_tuple_revocations(
                organization_id=principal.organization_id,
                aggregate_type="meeting",
                aggregate_id=meeting.id,
                tuples=self._meeting_tuples(meeting),
            )
            await uow.commit()

        if (
            self._google_meet is not None
            and meeting.external_calendar_id
            and meeting.external_event_id
        ):
            try:
                await self._google_meet.delete_calendar_event(
                    principal,
                    external_calendar_id=meeting.external_calendar_id,
                    external_event_id=meeting.external_event_id,
                )
            except _GOOGLE_SYNC_ERRORS:
                logger.warning(
                    "Failed to delete Google event %s for deleted meeting",
                    meeting.external_event_id,
                )

    @staticmethod
    def _meeting_tuples(meeting: Meeting) -> list[AuthzTupleSpec]:
        tuples = [
            AuthzTupleSpec(
                user_key=f"subscription:{meeting.subscription_id}",
                relation="subscription",
                object_key=f"meeting:{meeting.id}",
            )
        ]
        if meeting.client_id is not None:
            tuples.append(
                AuthzTupleSpec(
                    user_key=f"client:{meeting.client_id}",
                    relation="client",
                    object_key=f"meeting:{meeting.id}",
                )
            )
        if meeting.advisor_membership_id is not None:
            tuples.append(
                AuthzTupleSpec(
                    user_key=f"membership:{meeting.advisor_membership_id}",
                    relation="advisor",
                    object_key=f"meeting:{meeting.id}",
                )
            )
        if meeting.organizer_membership_id is not None:
            tuples.append(
                AuthzTupleSpec(
                    user_key=f"membership:{meeting.organizer_membership_id}",
                    relation="organizer_membership",
                    object_key=f"meeting:{meeting.id}",
                )
            )
        return tuples
