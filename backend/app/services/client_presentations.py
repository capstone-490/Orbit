from uuid import UUID

from app.dependencies.authentication import AuthPrincipal
from app.domain.authorization import AbstractAuthorizer, PrimaryAdvisorAuthorizer
from app.domain.entities import ClientPresentation
from app.domain.exceptions import ResourceNotFoundError
from app.domain.uow import AbstractUnitOfWork


class ClientPresentationService:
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
    ) -> list[ClientPresentation]:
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
                advisor_membership_id=principal.membership_id,
            )
            await self._authorizer.require_client_access(
                actor_membership_id=principal.membership_id,
                organization_id=principal.organization_id,
                client=client,
                relation="can_view",
            )
            return await uow.client_presentations.list_for_client(
                principal.organization_id,
                principal.subscription_id,
                client_id,
            )

    async def update_status(
        self,
        principal: AuthPrincipal,
        *,
        client_id: UUID,
        presentation_slug: str,
        status: str,
    ) -> ClientPresentation:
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
                advisor_membership_id=principal.membership_id,
            )
            await self._authorizer.require_client_access(
                actor_membership_id=principal.membership_id,
                organization_id=principal.organization_id,
                client=client,
                relation="can_edit",
            )
            updated = await uow.client_presentations.set_status(
                principal.organization_id,
                principal.subscription_id,
                client_id,
                presentation_slug,
                status,
            )
            if updated is None:
                raise ResourceNotFoundError("Presentation not found.")
            await uow.commit()
            return updated
