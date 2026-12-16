# 50% or more AI-generated code
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import RowMapping, func, insert, select, update
from sqlalchemy.exc import DBAPIError

from app.domain.entities import Meeting
from app.domain.enums import MeetingCompletionStatus, MeetingMode, OnboardingStage
from app.domain.exceptions import SlotOverlapConflictError
from app.domain.repositories import AbstractMeetingRepository
from app.domain.structs import MeetingListItem, TimeWindow
from app.infrastructure.repositories.helpers import (
    BaseSqlAlchemyRepository,
    _from_pg_tstzrange,
    _is_exclusion_violation,
    _to_pg_tstzrange,
    active_client_join_on,
    active_subscription_select,
    enum_or_none,
    subscription_pk_where,
)
from app.infrastructure.tables import clients_table as c
from app.infrastructure.tables import meetings_table as m


class SqlAlchemyMeetingRepository(BaseSqlAlchemyRepository, AbstractMeetingRepository):
    async def get_by_id(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        meeting_id: UUID,
        *,
        advisor_membership_id: UUID | None = None,
        for_update: bool = False,
    ) -> Meeting | None:
        stmt = active_subscription_select(m, organization_id, subscription_id).where(
            m.c.id == meeting_id
        )
        if advisor_membership_id is not None:
            stmt = stmt.where(m.c.advisor_membership_id == advisor_membership_id)
        if for_update:
            stmt = stmt.with_for_update()
        row = await self._first(stmt)
        return self._row_to_entity(row) if row is not None else None

    async def list_for_advisor(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        advisor_membership_id: UUID,
        *,
        client_id: UUID | None = None,
        completion_status: MeetingCompletionStatus | None = None,
        start_after: datetime | None = None,
        end_before: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
        newest_first: bool = False,
    ) -> list[MeetingListItem]:
        stmt = (
            select(
                m,
                c.c.display_name.label("client_display_name"),
                c.c.onboarding_stage.label("client_onboarding_stage"),
            )
            .outerjoin(c, active_client_join_on(m))
            .where(
                m.c.organization_id == organization_id,
                m.c.subscription_id == subscription_id,
                m.c.advisor_membership_id == advisor_membership_id,
                m.c.deleted_at.is_(None),
            )
            .limit(limit)
            .offset(offset)
        )
        start = func.lower(m.c.scheduled_range)
        if newest_first:
            stmt = stmt.order_by(start.desc(), m.c.id.desc())
        else:
            stmt = stmt.order_by(start.asc(), m.c.id.asc())
        if client_id is not None:
            stmt = stmt.where(m.c.client_id == client_id)
        if completion_status is not None:
            stmt = stmt.where(m.c.completion_status == completion_status.value)
        if start_after is not None and end_before is not None:
            stmt = stmt.where(
                m.c.scheduled_range.op("&&")(
                    _to_pg_tstzrange(TimeWindow(start_after, end_before))
                )
            )
        else:
            if start_after is not None:
                stmt = stmt.where(func.upper(m.c.scheduled_range) > start_after)
            if end_before is not None:
                stmt = stmt.where(func.lower(m.c.scheduled_range) < end_before)
        return [
            MeetingListItem(
                meeting=self._row_to_entity(row),
                client_display_name=row["client_display_name"],
                client_onboarding_stage=enum_or_none(
                    OnboardingStage, row["client_onboarding_stage"]
                ),
            )
            for row in await self._all(stmt)
        ]

    async def add(self, meeting: Meeting) -> None:
        stmt = (
            insert(m)
            .values(
                id=meeting.id,
                organization_id=meeting.organization_id,
                subscription_id=meeting.subscription_id,
                advisor_membership_id=meeting.advisor_membership_id,
                meeting_type_id=meeting.meeting_type_id,
                folder_id=meeting.folder_id,
                client_id=meeting.client_id,
                organizer_membership_id=meeting.organizer_membership_id,
                organizer_agent_id=meeting.organizer_agent_id,
                attendee_membership_ids=list(meeting.attendee_membership_ids),
                **self._mutable_values(meeting),
            )
            .returning(m.c.created_at, m.c.updated_at)
        )
        try:
            row = await self._one(stmt)
            meeting.created_at = row["created_at"]
            meeting.updated_at = row["updated_at"]
        except DBAPIError as exc:
            if _is_exclusion_violation(exc):
                raise SlotOverlapConflictError(
                    "The requested time conflicts with another meeting or booking."
                ) from exc
            raise

    async def save(self, meeting: Meeting) -> None:
        stmt = (
            update(m)
            .where(
                subscription_pk_where(
                    m, meeting.organization_id, meeting.subscription_id, meeting.id
                )
            )
            .values(**self._mutable_values(meeting))
            .returning(m.c.updated_at)
        )
        try:
            row = await self._first(stmt)
            if row is not None:
                meeting.updated_at = row["updated_at"]
        except DBAPIError as exc:
            if _is_exclusion_violation(exc):
                raise SlotOverlapConflictError(
                    "The requested time conflicts with another meeting or booking."
                ) from exc
            raise

    @staticmethod
    def _mutable_values(meeting: Meeting) -> dict[str, object]:
        return {
            "title": meeting.title,
            "category": meeting.category,
            "agenda": meeting.agenda,
            "meeting_mode": meeting.meeting_mode.value,
            "location_or_platform": meeting.location_or_platform,
            "meeting_url": meeting.meeting_url,
            "meeting_code": meeting.meeting_code,
            "external_calendar_id": meeting.external_calendar_id,
            "external_event_id": meeting.external_event_id,
            "is_busy": meeting.is_busy,
            "scheduled_range": _to_pg_tstzrange(meeting.scheduled_window),
            "completion_status": meeting.completion_status.value,
            "deleted_at": meeting.deleted_at,
        }

    @staticmethod
    def _row_to_entity(row: RowMapping) -> Meeting:
        return Meeting(
            id=row["id"],
            organization_id=row["organization_id"],
            subscription_id=row["subscription_id"],
            advisor_membership_id=row["advisor_membership_id"],
            meeting_type_id=row["meeting_type_id"],
            folder_id=row["folder_id"],
            client_id=row["client_id"],
            title=str(row["title"]),
            category=row["category"],
            agenda=row["agenda"],
            meeting_mode=MeetingMode(str(row["meeting_mode"])),
            location_or_platform=row["location_or_platform"],
            meeting_url=row["meeting_url"],
            meeting_code=row["meeting_code"],
            external_calendar_id=row["external_calendar_id"],
            external_event_id=row["external_event_id"],
            is_busy=bool(row["is_busy"]),
            organizer_membership_id=row["organizer_membership_id"],
            organizer_agent_id=row["organizer_agent_id"],
            attendee_membership_ids=tuple(row["attendee_membership_ids"] or ()),
            scheduled_window=_from_pg_tstzrange(row["scheduled_range"]),
            completion_status=MeetingCompletionStatus(str(row["completion_status"])),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            deleted_at=row["deleted_at"],
        )
