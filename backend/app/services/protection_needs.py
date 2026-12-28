# Below 50% Ai-generated code
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid7

from app.dependencies.authentication import AuthPrincipal
from app.domain.authorization import AbstractAuthorizer, PrimaryAdvisorAuthorizer
from app.domain.entities import ClientProtectionNeed
from app.domain.enums import ProtectionNeedType
from app.domain.exceptions import ProtectionNeedNotFoundError
from app.domain.uow import AbstractUnitOfWork


class ProtectionNeedService:
    def __init__(
        self,
        uow: AbstractUnitOfWork,
        authorizer: AbstractAuthorizer | None = None,
    ) -> None:
        self._uow = uow
        self._authorizer = authorizer or PrimaryAdvisorAuthorizer()

    async def list_for_client(
        self,
        principal: AuthPrincipal,
        *,
        client_id: UUID,
    ) -> list[ClientProtectionNeed]:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            client = await uow.clients.get_by_id(
                principal.organization_id, principal.subscription_id, client_id
            )
            await self._authorizer.require_client_access(
                actor_membership_id=principal.membership_id,
                organization_id=principal.organization_id,
                client=client,
                relation="can_view",
            )
            return await uow.protection_needs.list_by_client(
                principal.organization_id, principal.subscription_id, client_id
            )

    async def create_many(
        self,
        principal: AuthPrincipal,
        *,
        client_id: UUID,
        items: list[tuple[ProtectionNeedType, Decimal, bool]],
    ) -> list[ClientProtectionNeed]:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            client = await uow.clients.get_by_id(
                principal.organization_id,
                principal.subscription_id,
                client_id,
                for_update=True,
            )
            await self._authorizer.require_client_access(
                actor_membership_id=principal.membership_id,
                organization_id=principal.organization_id,
                client=client,
                relation="can_edit",
            )
            needs = [
                ClientProtectionNeed(
                    id=uuid7(),
                    organization_id=principal.organization_id,
                    subscription_id=principal.subscription_id,
                    client_id=client_id,
                    need_type=need_type,
                    amount=amount,
                    is_secured=is_secured,
                )
                for need_type, amount, is_secured in items
            ]
            await uow.protection_needs.add_many(needs)
            await uow.commit()
            return needs

    async def update_need(
        self,
        principal: AuthPrincipal,
        *,
        client_id: UUID,
        need_id: UUID,
        need_type: ProtectionNeedType | None = None,
        amount: Decimal | None = None,
        is_secured: bool | None = None,
    ) -> ClientProtectionNeed:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            client = await uow.clients.get_by_id(
                principal.organization_id, principal.subscription_id, client_id
            )
            await self._authorizer.require_client_access(
                actor_membership_id=principal.membership_id,
                organization_id=principal.organization_id,
                client=client,
                relation="can_edit",
            )
            need = await uow.protection_needs.get_by_id(
                principal.organization_id,
                principal.subscription_id,
                client_id,
                need_id,
                for_update=True,
            )
            if need is None:
                raise ProtectionNeedNotFoundError("Protection need not found.")
            if need_type is not None:
                need.need_type = need_type
            if amount is not None:
                need.amount = amount
            if is_secured is not None:
                need.is_secured = is_secured
            need.__post_init__()
            await uow.protection_needs.save(need)
            await uow.commit()
            return need

    async def delete_need(
        self,
        principal: AuthPrincipal,
        *,
        client_id: UUID,
        need_id: UUID,
        now: datetime,
    ) -> None:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            client = await uow.clients.get_by_id(
                principal.organization_id, principal.subscription_id, client_id
            )
            await self._authorizer.require_client_access(
                actor_membership_id=principal.membership_id,
                organization_id=principal.organization_id,
                client=client,
                relation="can_delete",
            )
            need = await uow.protection_needs.get_by_id(
                principal.organization_id,
                principal.subscription_id,
                client_id,
                need_id,
                for_update=True,
            )
            if need is None:
                raise ProtectionNeedNotFoundError("Protection need not found.")
            need.soft_delete(now=now)
            await uow.protection_needs.save(need)
            await uow.commit()
