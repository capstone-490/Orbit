# Below 50% AI-generated code
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import RowMapping, and_, select, update

from app.domain.entities import AdvisorProfile
from app.domain.repositories import AbstractAdvisorRepository
from app.domain.structs import AdvisorBookingLinkSummary
from app.infrastructure.repositories.helpers import BaseSqlAlchemyRepository
from app.infrastructure.tables import advisor_profiles_table as ap
from app.infrastructure.tables import meeting_types_table as mt
from app.infrastructure.tables import public_booking_links_table as pbl


class SqlAlchemyAdvisorRepository(BaseSqlAlchemyRepository, AbstractAdvisorRepository):
    async def get_by_membership_id(
        self,
        organization_id: UUID,
        membership_id: UUID,
        *,
        for_update: bool = False,
    ) -> AdvisorProfile | None:
        stmt = select(ap).where(
            ap.c.organization_id == organization_id,
            ap.c.membership_id == membership_id,
        )
        if for_update:
            stmt = stmt.with_for_update()
        row = await self._first(stmt)
        return self._row_to_entity(row) if row is not None else None

    async def list_active_booking_links(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        advisor_membership_id: UUID,
        now: datetime,
    ) -> list[AdvisorBookingLinkSummary]:
        stmt = (
            select(
                pbl.c.id,
                pbl.c.public_token,
                pbl.c.title,
                mt.c.slug.label("meeting_type_slug"),
                mt.c.title.label("meeting_type_title"),
                mt.c.duration_minutes,
                pbl.c.expires_at,
            )
            .join(
                mt,
                and_(
                    mt.c.organization_id == pbl.c.organization_id,
                    mt.c.subscription_id == pbl.c.subscription_id,
                    mt.c.id == pbl.c.meeting_type_id,
                    mt.c.is_active.is_(True),
                ),
            )
            .where(
                pbl.c.organization_id == organization_id,
                pbl.c.subscription_id == subscription_id,
                pbl.c.advisor_membership_id == advisor_membership_id,
                pbl.c.is_active.is_(True),
                pbl.c.expires_at > now,
            )
            .order_by(pbl.c.created_at.asc(), mt.c.slug.asc())
        )
        rows = await self._all(stmt)
        return [
            AdvisorBookingLinkSummary(
                id=row["id"],
                public_token=str(row["public_token"]),
                title=str(row["title"]),
                meeting_type_slug=str(row["meeting_type_slug"]),
                meeting_type_title=str(row["meeting_type_title"]),
                duration_minutes=int(row["duration_minutes"]),
                expires_at=row["expires_at"],
            )
            for row in rows
        ]

    async def save(self, profile: AdvisorProfile) -> None:
        stmt = (
            update(ap)
            .where(
                ap.c.organization_id == profile.organization_id,
                ap.c.membership_id == profile.membership_id,
            )
            .values(
                display_name=profile.display_name,
                license_number=profile.license_number,
                jurisdictions=list(profile.jurisdictions),
                timezone=profile.timezone,
                booking_enabled=profile.booking_enabled,
            )
            .returning(ap.c.updated_at)
        )
        row = await self._first(stmt)
        if row is not None:
            profile.updated_at = row["updated_at"]

    @staticmethod
    def _row_to_entity(row: RowMapping) -> AdvisorProfile:
        return AdvisorProfile(
            id=row["id"],
            organization_id=row["organization_id"],
            membership_id=row["membership_id"],
            display_name=str(row["display_name"]),
            license_number=row["license_number"],
            jurisdictions=tuple(row["jurisdictions"] or ()),
            supervisory_membership_id=row["supervisory_membership_id"],
            timezone=str(row["timezone"]),
            booking_enabled=bool(row["booking_enabled"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
