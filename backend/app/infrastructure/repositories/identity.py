# 50% or more AI-generated code
from __future__ import annotations

import secrets
from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID, uuid7

from sqlalchemy import RowMapping, and_, func, insert, literal, select, update
from sqlalchemy.exc import DBAPIError

from app.domain.entities import AdvisorSessionRecord
from app.domain.exceptions import DuplicateEmailError
from app.domain.repositories import AbstractIdentityRepository
from app.infrastructure.repositories.helpers import (
    BaseSqlAlchemyRepository,
    _is_unique_violation,
)
from app.infrastructure.tables import advisor_profiles_table as ap
from app.infrastructure.tables import availability_rules_table as ar
from app.infrastructure.tables import identities_table as i
from app.infrastructure.tables import local_credentials_table as lc
from app.infrastructure.tables import meeting_types_table as mt
from app.infrastructure.tables import memberships_table as m
from app.infrastructure.tables import organizations_table as o
from app.infrastructure.tables import password_reset_tokens_table as prt
from app.infrastructure.tables import public_booking_links_table as pbl
from app.infrastructure.tables import subscriptions_table as s


class SqlAlchemyIdentityRepository(
    BaseSqlAlchemyRepository, AbstractIdentityRepository
):
    async def provision_local_advisor(
        self,
        *,
        identity_id: UUID,
        organization_id: UUID,
        subscription_id: UUID,
        membership_id: UUID,
        advisor_profile_id: UUID,
        email: str,
        display_name: str,
        organization_name: str,
        timezone: str,
        password_hash: str,
    ) -> AdvisorSessionRecord:
        normalized_email = email.strip().lower()
        clean_name = display_name.strip()
        clean_org_name = organization_name.strip()

        try:
            await self._session.execute(
                insert(i).values(
                    id=identity_id,
                    issuer="local",
                    subject=str(identity_id),
                    email=normalized_email,
                    status="active",
                )
            )
        except DBAPIError as exc:
            if _is_unique_violation(exc, "uq_identities_local_email"):
                raise DuplicateEmailError(
                    "An account with this email already exists."
                ) from exc
            raise

        await self._session.execute(
            insert(lc).values(identity_id=identity_id, password_hash=password_hash)
        )
        # Deferred constraint trigger verifies default subscription exists before COMMIT.
        await self._session.execute(
            insert(o).values(
                id=organization_id,
                name=clean_org_name,
                owner_identity_id=identity_id,
                status="active",
            )
        )
        # Lock RLS immediately to the newly created tenant before tenant-scoped inserts.
        await self._session.execute(
            select(
                func.set_config("app.current_org_id", str(organization_id), True),
                func.set_config("app.bypass_rls", "off", True),
                func.set_config("app.actor_id", str(membership_id), True),
                func.set_config("app.actor_type", "membership", True),
            )
        )
        await self._session.execute(
            insert(s).values(
                id=subscription_id,
                organization_id=organization_id,
                name="Default Portfolio",
                purpose="default",
                is_default=True,
                status="active",
            )
        )
        await self._session.execute(
            insert(m).values(
                id=membership_id,
                organization_id=organization_id,
                identity_id=identity_id,
                status="active",
            )
        )
        await self._session.execute(
            insert(ap).values(
                id=advisor_profile_id,
                organization_id=organization_id,
                membership_id=membership_id,
                display_name=clean_name,
                timezone=timezone,
                booking_enabled=True,
            )
        )

        # Provision default schedule so new advisors have bookable slots immediately.
        default_meeting_type_id = uuid7()
        await self._session.execute(
            insert(mt).values(
                id=default_meeting_type_id,
                organization_id=organization_id,
                subscription_id=subscription_id,
                advisor_membership_id=membership_id,
                slug="intro-consultation",
                title="Introduction Meeting",
                description="Initial consultation to discuss your financial goals.",
                duration_minutes=45,
                slot_interval_minutes=30,
                buffer_before_minutes=0,
                buffer_after_minutes=15,
                minimum_notice_minutes=60,
                max_days_in_advance=60,
                meeting_mode="video",
                is_active=True,
            )
        )
        await self._session.execute(
            insert(pbl).values(
                id=uuid7(),
                organization_id=organization_id,
                subscription_id=subscription_id,
                organizer_membership_id=membership_id,
                advisor_membership_id=membership_id,
                meeting_type_id=default_meeting_type_id,
                public_token=secrets.token_urlsafe(16),
                title=f"Book with {clean_name}",
                is_active=True,
                hold_ttl_seconds=300,
                expires_at=datetime.now(UTC) + timedelta(days=365),
            )
        )
        today = date.today()
        await self._session.execute(
            insert(ar).values(
                [
                    {
                        "id": uuid7(),
                        "organization_id": organization_id,
                        "advisor_membership_id": membership_id,
                        "day_of_week": dow,
                        "start_time": time(8, 0),
                        "end_time": time(17, 0),
                        "timezone": timezone,
                        "is_active": True,
                        "valid_from": today,
                    }
                    for dow in range(1, 6)
                ]
            )
        )

        return AdvisorSessionRecord(
            identity_id=identity_id,
            organization_id=organization_id,
            subscription_id=subscription_id,
            membership_id=membership_id,
            advisor_profile_id=advisor_profile_id,
            email=normalized_email,
            display_name=clean_name,
            timezone=timezone,
        )

    async def get_local_advisor_by_email(
        self, email: str
    ) -> AdvisorSessionRecord | None:
        """Requires bypass_rls=True during pre-auth login / forgot-password lookup."""
        stmt = (
            select(
                i.c.id.label("identity_id"),
                m.c.organization_id,
                s.c.id.label("subscription_id"),
                m.c.id.label("membership_id"),
                ap.c.id.label("advisor_profile_id"),
                i.c.email,
                ap.c.display_name,
                ap.c.timezone,
                lc.c.password_hash,
            )
            .join(lc, lc.c.identity_id == i.c.id)
            .join(m, and_(m.c.identity_id == i.c.id, m.c.status == "active"))
            .join(o, and_(o.c.id == m.c.organization_id, o.c.status == "active"))
            .join(
                s,
                and_(
                    s.c.organization_id == m.c.organization_id,
                    s.c.is_default.is_(True),
                    s.c.status == "active",
                ),
            )
            .join(
                ap,
                and_(
                    ap.c.organization_id == m.c.organization_id,
                    ap.c.membership_id == m.c.id,
                ),
            )
            .where(
                i.c.issuer == "local",
                func.lower(i.c.email) == email.strip().lower(),
                i.c.status == "active",
                i.c.deleted_at.is_(None),
            )
            .order_by(m.c.joined_at.asc())
            .limit(1)
        )
        row = await self._first(stmt)
        return self._row_to_record(row) if row is not None else None

    async def get_advisor_session_by_membership(
        self,
        *,
        organization_id: UUID,
        membership_id: UUID,
        subscription_id: UUID,
    ) -> AdvisorSessionRecord | None:
        stmt = (
            select(
                i.c.id.label("identity_id"),
                m.c.organization_id,
                s.c.id.label("subscription_id"),
                m.c.id.label("membership_id"),
                ap.c.id.label("advisor_profile_id"),
                i.c.email,
                ap.c.display_name,
                ap.c.timezone,
            )
            .join(
                i,
                and_(
                    i.c.id == m.c.identity_id,
                    i.c.status == "active",
                    i.c.deleted_at.is_(None),
                ),
            )
            .join(o, and_(o.c.id == m.c.organization_id, o.c.status == "active"))
            .join(
                s,
                and_(
                    s.c.organization_id == m.c.organization_id,
                    s.c.id == subscription_id,
                    s.c.status == "active",
                ),
            )
            .join(
                ap,
                and_(
                    ap.c.organization_id == m.c.organization_id,
                    ap.c.membership_id == m.c.id,
                ),
            )
            .where(
                m.c.organization_id == organization_id,
                m.c.id == membership_id,
                m.c.status == "active",
            )
        )
        row = await self._first(stmt)
        return self._row_to_record(row) if row is not None else None

    async def replace_password_reset_token(
        self, *, identity_id: UUID, token_hash: str, expires_at: datetime
    ) -> None:
        await self._session.execute(
            update(prt)
            .where(prt.c.identity_id == identity_id, prt.c.used_at.is_(None))
            .values(used_at=func.now())
        )
        await self._session.execute(
            insert(prt).values(
                id=uuid7(),
                identity_id=identity_id,
                token_hash=token_hash,
                expires_at=expires_at,
            )
        )

    async def is_reset_token_valid(self, *, token_hash: str, now: datetime) -> bool:
        stmt = select(literal(1)).where(
            prt.c.token_hash == token_hash,
            prt.c.used_at.is_(None),
            prt.c.expires_at > now,
        )
        return (await self._scalar_one_or_none(stmt)) is not None

    async def consume_reset_token_and_update_password(
        self, *, token_hash: str, new_password_hash: str, now: datetime
    ) -> UUID | None:
        identity_id = await self._scalar_one_or_none(
            update(prt)
            .where(
                prt.c.token_hash == token_hash,
                prt.c.used_at.is_(None),
                prt.c.expires_at > now,
            )
            .values(used_at=now)
            .returning(prt.c.identity_id)
        )
        if identity_id is None:
            return None
        await self._session.execute(
            update(lc)
            .where(lc.c.identity_id == identity_id)
            .values(password_hash=new_password_hash, password_updated_at=now)
        )
        return identity_id

    @staticmethod
    def _row_to_record(row: RowMapping) -> AdvisorSessionRecord:
        return AdvisorSessionRecord(
            identity_id=row["identity_id"],
            organization_id=row["organization_id"],
            subscription_id=row["subscription_id"],
            membership_id=row["membership_id"],
            advisor_profile_id=row["advisor_profile_id"],
            email=str(row["email"]),
            display_name=str(row["display_name"]),
            timezone=str(row["timezone"]),
            password_hash=row.get("password_hash"),
        )
