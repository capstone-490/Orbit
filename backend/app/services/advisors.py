# Below 50% AI-generated code
from __future__ import annotations

from datetime import datetime
from enum import Enum

from app.dependencies.authentication import AuthPrincipal
from app.domain.entities import AdvisorProfile
from app.domain.exceptions import AdvisorProfileNotFoundError
from app.domain.structs import AdvisorBookingLinkSummary
from app.domain.uow import AbstractUnitOfWork


class _Unset(Enum):
    TOKEN = "UNSET"


UNSET = _Unset.TOKEN


class AdvisorService:
    def __init__(self, uow: AbstractUnitOfWork) -> None:
        self._uow = uow

    async def get_my_profile(self, principal: AuthPrincipal) -> AdvisorProfile:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            profile = await uow.advisors.get_by_membership_id(
                principal.organization_id, principal.membership_id
            )
            if profile is None:
                raise AdvisorProfileNotFoundError("Advisor profile not found.")
            return profile

    async def list_my_booking_links(
        self, principal: AuthPrincipal, *, now: datetime
    ) -> list[AdvisorBookingLinkSummary]:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            return await uow.advisors.list_active_booking_links(
                principal.organization_id,
                principal.subscription_id,
                principal.membership_id,
                now=now,
            )

    async def update_my_profile(
        self,
        principal: AuthPrincipal,
        *,
        display_name: str | None = None,
        license_number: str | None | _Unset = UNSET,
        jurisdictions: list[str] | None | _Unset = UNSET,
        timezone: str | None = None,
        booking_enabled: bool | None = None,
    ) -> AdvisorProfile:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            profile = await uow.advisors.get_by_membership_id(
                principal.organization_id, principal.membership_id, for_update=True
            )
            if profile is None:
                raise AdvisorProfileNotFoundError("Advisor profile not found.")

            if display_name is not None:
                profile.display_name = display_name.strip()
            if license_number is not UNSET:
                profile.license_number = (
                    str(license_number).strip() if license_number else None
                )
            if jurisdictions is not UNSET:
                profile.jurisdictions = tuple(
                    j.strip()
                    for j in (jurisdictions or [])
                    if j.strip()  # type: ignore[union-attr]
                )
            if timezone is not None:
                profile.timezone = timezone
            if booking_enabled is not None:
                profile.booking_enabled = booking_enabled

            profile.__post_init__()
            await uow.advisors.save(profile)
            await uow.commit()
            return profile
