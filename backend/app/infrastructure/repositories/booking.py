# 50% or more AI-generated code

# this file contains the sqlachemy repository implementations
# repositories handle communication between the app and postgres
# convert database results into domain entities before returning them
# keep sql queries and database specific logic out of domain classes

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid7

from sqlalchemy import RowMapping, and_, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import DBAPIError

from app.domain.entities import Booking, MeetingType
from app.domain.enums import BookingStatus
from app.domain.exceptions import HoldExpiredError, SlotOverlapConflictError
from app.domain.repositories import AbstractBookingRepository
from app.domain.structs import BookingNotificationContext, BufferConfig, TimeWindow
from app.infrastructure.repositories.helpers import (
    BaseSqlAlchemyRepository,
    _from_pg_tstzrange,
    _is_exclusion_violation,
    _to_pg_tstzrange,
    subscription_pk_where,
)
from app.infrastructure.tables import advisor_profiles_table as ap
from app.infrastructure.tables import bookings_table as b
from app.infrastructure.tables import clients_table as c
from app.infrastructure.tables import identities_table as i
from app.infrastructure.tables import meeting_types_table as mt
from app.infrastructure.tables import meetings_table as m
from app.infrastructure.tables import memberships_table as mem
from app.infrastructure.tables import public_prospects_table as pp


class SqlAlchemyBookingRepository(BaseSqlAlchemyRepository, AbstractBookingRepository):
    async def get_by_id(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        booking_id: UUID,
        *,
        for_update: bool = False,
    ) -> Booking | None:
        stmt = select(b).where(
            subscription_pk_where(b, organization_id, subscription_id, booking_id)
        )
        if for_update:
            stmt = stmt.with_for_update()
        row = await self._first(stmt)
        return self._row_to_entity(row) if row is not None else None

    async def get_by_idempotency_key(
        self, organization_id: UUID, idempotency_key: str
    ) -> Booking | None:
        stmt = select(b).where(
            b.c.organization_id == organization_id,
            b.c.idempotency_key == idempotency_key,
        )
        row = await self._first(stmt)
        return self._row_to_entity(row) if row is not None else None

    async def get_by_cancel_token_hash(
        self, cancel_token_hash: str, *, for_update: bool = False
    ) -> Booking | None:
        stmt = select(b).where(b.c.cancel_token_hash == cancel_token_hash)
        if for_update:
            stmt = stmt.with_for_update()
        row = await self._first(stmt)
        return self._row_to_entity(row) if row is not None else None

    async def get_notification_context(
        self,
        *,
        organization_id: UUID,
        subscription_id: UUID,
        booking_id: UUID,
    ) -> BookingNotificationContext | None:
        stmt = (
            select(
                i.c.email.label("advisor_email"),
                func.coalesce(ap.c.display_name, "Financial Advisor").label(
                    "advisor_name"
                ),
                func.coalesce(ap.c.timezone, "America/Toronto").label(
                    "advisor_timezone"
                ),
                func.coalesce(pp.c.email, c.c.email).label("prospect_email"),
                func.coalesce(pp.c.full_name, c.c.display_name).label("prospect_name"),
                m.c.meeting_url.label("meeting_url"),
            )
            .select_from(b)
            .outerjoin(
                mem,
                and_(
                    mem.c.organization_id == b.c.organization_id,
                    mem.c.id == b.c.advisor_membership_id,
                ),
            )
            .outerjoin(i, i.c.id == mem.c.identity_id)
            .outerjoin(
                ap,
                and_(
                    ap.c.organization_id == b.c.organization_id,
                    ap.c.membership_id == b.c.advisor_membership_id,
                ),
            )
            .outerjoin(
                pp,
                and_(
                    pp.c.organization_id == b.c.organization_id,
                    pp.c.subscription_id == b.c.subscription_id,
                    pp.c.id == b.c.prospect_id,
                ),
            )
            .outerjoin(
                c,
                and_(
                    c.c.organization_id == b.c.organization_id,
                    c.c.subscription_id == b.c.subscription_id,
                    c.c.id == b.c.client_id,
                ),
            )
            .outerjoin(
                m,
                and_(
                    m.c.organization_id == b.c.organization_id,
                    m.c.subscription_id == b.c.subscription_id,
                    m.c.id == b.c.internal_meeting_id,
                ),
            )
            .where(
                subscription_pk_where(b, organization_id, subscription_id, booking_id)
            )
        )
        row = await self._first(stmt)
        if row is None:
            return None
        return BookingNotificationContext(
            advisor_email=row["advisor_email"],
            advisor_name=str(row["advisor_name"]),
            advisor_timezone=str(row["advisor_timezone"]),
            prospect_email=row["prospect_email"],
            prospect_name=row["prospect_name"],
            meeting_url=row["meeting_url"],
        )

    async def add(self, booking: Booking) -> None:
        stmt = insert(b).values(
            id=booking.id,
            organization_id=booking.organization_id,
            subscription_id=booking.subscription_id,
            advisor_membership_id=booking.advisor_membership_id,
            booking_link_id=booking.booking_link_id,
            meeting_type_id=booking.meeting_type_id,
            rescheduled_from_id=booking.rescheduled_from_id,
            idempotency_key=booking.idempotency_key,
            prospect_timezone=booking.prospect_timezone,
            **self._mutable_values(booking),
        )
        try:
            await self._session.execute(stmt)
        except DBAPIError as exc:
            if _is_exclusion_violation(exc):
                raise SlotOverlapConflictError(
                    "The selected time slot conflicts with an existing booking or advisor meeting."
                ) from exc
            raise

    async def save(self, booking: Booking) -> None:
        stmt = (
            update(b)
            .where(
                subscription_pk_where(
                    b, booking.organization_id, booking.subscription_id, booking.id
                )
            )
            .values(**self._mutable_values(booking))
        )
        try:
            await self._session.execute(stmt)
            if booking.internal_meeting_id is not None and (
                booking.meeting_topic or booking.prospect_notes
            ):
                await self._session.execute(
                    update(m)
                    .where(
                        subscription_pk_where(
                            m,
                            booking.organization_id,
                            booking.subscription_id,
                            booking.internal_meeting_id,
                        )
                    )
                    .values(
                        agenda=func.coalesce(
                            m.c.agenda,
                            booking.meeting_topic or booking.prospect_notes,
                        )
                    )
                )
        except DBAPIError as exc:
            if _is_exclusion_violation(exc):
                raise SlotOverlapConflictError(
                    "The updated time slot conflicts with an existing booking or advisor meeting."
                ) from exc
            raise

    async def upsert_prospect_and_provision_client(
        self,
        *,
        organization_id: UUID,
        subscription_id: UUID,
        advisor_membership_id: UUID,
        email: str,
        full_name: str,
        phone: str | None,
        company_name: str | None,
    ) -> tuple[UUID, UUID | None]:
        normalized_email = email.strip().lower()
        normalized_name = full_name.strip()

        prospect_insert = pg_insert(pp).values(
            id=uuid7(),
            organization_id=organization_id,
            subscription_id=subscription_id,
            email=normalized_email,
            full_name=normalized_name,
            phone=phone,
            company_name=company_name,
        )
        prospect_row = await self._one(
            prospect_insert.on_conflict_do_update(
                index_elements=[
                    pp.c.organization_id,
                    pp.c.subscription_id,
                    func.lower(pp.c.email),
                ],
                set_={
                    "full_name": prospect_insert.excluded.full_name,
                    "phone": func.coalesce(prospect_insert.excluded.phone, pp.c.phone),
                    "company_name": func.coalesce(
                        prospect_insert.excluded.company_name, pp.c.company_name
                    ),
                },
            ).returning(pp.c.id, pp.c.linked_client_id)
        )

        prospect_id: UUID = prospect_row["id"]
        client_id: UUID | None = prospect_row["linked_client_id"]
        if client_id is None:
            client_insert = pg_insert(c).values(
                id=uuid7(),
                organization_id=organization_id,
                subscription_id=subscription_id,
                display_name=normalized_name,
                email=normalized_email,
                phone=phone,
                primary_advisor_membership_id=advisor_membership_id,
                status="provisioning",
            )
            client_id = await self._scalar_one(
                client_insert.on_conflict_do_update(
                    index_elements=[
                        c.c.organization_id,
                        c.c.subscription_id,
                        func.lower(c.c.email),
                    ],
                    index_where=c.c.deleted_at.is_(None) & c.c.email.is_not(None),
                    set_={
                        "phone": func.coalesce(c.c.phone, client_insert.excluded.phone)
                    },
                ).returning(c.c.id)
            )
            await self._session.execute(
                update(pp)
                .where(
                    subscription_pk_where(
                        pp, organization_id, subscription_id, prospect_id
                    )
                )
                .values(linked_client_id=client_id)
            )

        return prospect_id, client_id

    async def create_internal_meeting(
        self,
        *,
        booking: Booking,
        meeting_type: MeetingType,
        prospect_full_name: str,
        prospect_email: str,
        now: datetime | None = None,
    ) -> UUID:
        effective_now = now or datetime.now(UTC)
        meeting_id = uuid7()
        try:
            await self._session.execute(
                insert(m).values(
                    id=meeting_id,
                    organization_id=booking.organization_id,
                    subscription_id=booking.subscription_id,
                    advisor_membership_id=booking.advisor_membership_id,
                    meeting_type_id=meeting_type.id,
                    client_id=booking.client_id,
                    title=f"{meeting_type.title} — {prospect_full_name}",
                    agenda=booking.meeting_topic or booking.prospect_notes,
                    meeting_mode=meeting_type.meeting_mode.value,
                    is_busy=False,
                    organizer_membership_id=booking.advisor_membership_id,
                    scheduled_range=_to_pg_tstzrange(booking.slot_window),
                    completion_status="scheduled",
                )
            )
            linked_booking_id = await self._scalar_one_or_none(
                update(b)
                .where(
                    subscription_pk_where(
                        b, booking.organization_id, booking.subscription_id, booking.id
                    ),
                    b.c.status == BookingStatus.HELD.value,
                    b.c.hold_expires_at > effective_now,
                )
                .values(internal_meeting_id=meeting_id)
                .returning(b.c.id)
            )
            if linked_booking_id is None:
                raise HoldExpiredError(
                    "Could not associate internal meeting with booking: hold is missing or expired."
                )
            booking.internal_meeting_id = meeting_id
            await self._session.execute(
                update(m)
                .where(
                    subscription_pk_where(
                        m, booking.organization_id, booking.subscription_id, meeting_id
                    )
                )
                .values(is_busy=True)
            )
        except DBAPIError as exc:
            if _is_exclusion_violation(exc):
                raise SlotOverlapConflictError(
                    "Advisor already has an overlapping internal meeting."
                ) from exc
            raise
        return meeting_id

    async def update_internal_meeting_schedule(
        self,
        *,
        organization_id: UUID,
        subscription_id: UUID,
        internal_meeting_id: UUID,
        new_slot: TimeWindow,
    ) -> None:
        stmt = (
            update(m)
            .where(
                subscription_pk_where(
                    m, organization_id, subscription_id, internal_meeting_id
                )
            )
            .values(
                scheduled_range=_to_pg_tstzrange(new_slot),
                completion_status="rescheduled",
            )
        )
        try:
            await self._session.execute(stmt)
        except DBAPIError as exc:
            if _is_exclusion_violation(exc):
                raise SlotOverlapConflictError(
                    "Rescheduled slot overlaps with an existing internal meeting."
                ) from exc
            raise

    async def sync_from_internal_meeting_reschedule(
        self,
        *,
        organization_id: UUID,
        subscription_id: UUID,
        internal_meeting_id: UUID,
        new_slot: TimeWindow,
    ) -> None:
        row = await self._first(
            select(
                b.c.id,
                mt.c.buffer_before_minutes,
                mt.c.buffer_after_minutes,
            )
            .join(
                mt,
                and_(
                    mt.c.organization_id == b.c.organization_id,
                    mt.c.subscription_id == b.c.subscription_id,
                    mt.c.id == b.c.meeting_type_id,
                ),
            )
            .where(
                b.c.organization_id == organization_id,
                b.c.subscription_id == subscription_id,
                b.c.internal_meeting_id == internal_meeting_id,
                b.c.status.in_(
                    (BookingStatus.HELD.value, BookingStatus.CONFIRMED.value)
                ),
            )
            .with_for_update(of=b)
        )
        if row is None:
            return
        buffers = BufferConfig(
            before_minutes=int(row["buffer_before_minutes"]),
            after_minutes=int(row["buffer_after_minutes"]),
        )
        reserved_window = buffers.expand(new_slot)
        try:
            await self._session.execute(
                update(b)
                .where(
                    subscription_pk_where(
                        b, organization_id, subscription_id, row["id"]
                    )
                )
                .values(
                    slot_range=_to_pg_tstzrange(new_slot),
                    reserved_range=_to_pg_tstzrange(reserved_window),
                    version=b.c.version + 1,
                )
            )
        except DBAPIError as exc:
            if _is_exclusion_violation(exc):
                raise SlotOverlapConflictError(
                    "The rescheduled meeting conflicts with another booking."
                ) from exc
            raise

    async def cancel_by_internal_meeting(
        self,
        *,
        organization_id: UUID,
        subscription_id: UUID,
        internal_meeting_id: UUID,
        now: datetime,
        reason: str = "Cancelled by advisor",
    ) -> None:
        await self._session.execute(
            update(b)
            .where(
                b.c.organization_id == organization_id,
                b.c.subscription_id == subscription_id,
                b.c.internal_meeting_id == internal_meeting_id,
                b.c.status.in_(
                    (BookingStatus.HELD.value, BookingStatus.CONFIRMED.value)
                ),
            )
            .values(
                status=BookingStatus.CANCELLED.value,
                hold_expires_at=None,
                cancelled_at=now,
                cancellation_reason=func.coalesce(b.c.cancellation_reason, reason),
                version=b.c.version + 1,
            )
        )

    async def cancel_internal_meeting(
        self,
        *,
        organization_id: UUID,
        subscription_id: UUID,
        internal_meeting_id: UUID,
    ) -> None:
        await self._session.execute(
            update(m)
            .where(
                subscription_pk_where(
                    m, organization_id, subscription_id, internal_meeting_id
                )
            )
            .values(completion_status="cancelled", is_busy=False)
        )

    @staticmethod
    def _mutable_values(booking: Booking) -> dict[str, object]:
        return {
            "prospect_id": booking.prospect_id,
            "client_id": booking.client_id,
            "internal_meeting_id": booking.internal_meeting_id,
            "status": booking.status.value,
            "slot_range": _to_pg_tstzrange(booking.slot_window),
            "reserved_range": _to_pg_tstzrange(booking.reserved_window),
            "meeting_topic": booking.meeting_topic,
            "prospect_notes": booking.prospect_notes,
            "hold_expires_at": booking.hold_expires_at,
            "cancel_token_hash": booking.cancel_token_hash,
            "cancelled_at": booking.cancelled_at,
            "cancellation_reason": booking.cancellation_reason,
            "version": booking.version,
        }

    @staticmethod
    def _row_to_entity(row: RowMapping) -> Booking:
        return Booking(
            id=row["id"],
            organization_id=row["organization_id"],
            subscription_id=row["subscription_id"],
            advisor_membership_id=row["advisor_membership_id"],
            booking_link_id=row["booking_link_id"],
            meeting_type_id=row["meeting_type_id"],
            prospect_id=row["prospect_id"],
            client_id=row["client_id"],
            internal_meeting_id=row["internal_meeting_id"],
            status=BookingStatus(str(row["status"])),
            slot_window=_from_pg_tstzrange(row["slot_range"]),
            reserved_window=_from_pg_tstzrange(row["reserved_range"]),
            prospect_timezone=str(row["prospect_timezone"]),
            meeting_topic=row["meeting_topic"],
            prospect_notes=row["prospect_notes"],
            hold_expires_at=row["hold_expires_at"],
            cancel_token_hash=row["cancel_token_hash"],
            cancelled_at=row["cancelled_at"],
            cancellation_reason=row["cancellation_reason"],
            rescheduled_from_id=row["rescheduled_from_id"],
            idempotency_key=str(row["idempotency_key"]),
            version=int(row["version"]),
        )
