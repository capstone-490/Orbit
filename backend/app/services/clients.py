# 50% or more AI-generated code
from __future__ import annotations

from datetime import date, datetime
from uuid import UUID, uuid7

from app.dependencies.authentication import AuthPrincipal
from app.domain.authorization import AbstractAuthorizer, PrimaryAdvisorAuthorizer
from app.domain.entities import AuthzTupleSpec, Client
from app.domain.enums import ClientStatus, OnboardingStage
from app.domain.exceptions import ValidationDomainError
from app.domain.uow import AbstractUnitOfWork

UNSET = object()


class ClientService:
    def __init__(
        self,
        uow: AbstractUnitOfWork,
        authorizer: AbstractAuthorizer | None = None,
    ) -> None:
        self._uow = uow
        self._authorizer = authorizer or PrimaryAdvisorAuthorizer()

    async def list_clients(
        self,
        principal: AuthPrincipal,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Client]:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            return await uow.clients.list_by_subscription(
                principal.organization_id,
                principal.subscription_id,
                advisor_membership_id=principal.membership_id,
                limit=limit,
                offset=offset,
            )

    async def get_client(
        self,
        principal: AuthPrincipal,
        *,
        client_id: UUID,
    ) -> Client:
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
            )
            return await self._authorizer.require_client_access(
                actor_membership_id=principal.membership_id,
                organization_id=principal.organization_id,
                client=client,
                relation="can_view",
            )

    async def create_client(
        self,
        principal: AuthPrincipal,
        *,
        display_name: str,
        email: str | None = None,
        phone: str | None = None,
        address: str | None = None,
        date_of_birth: date | None = None,
        occupation: str | None = None,
        onboarding_stage: OnboardingStage | None = None,
    ) -> Client:
        client = Client(
            id=uuid7(),
            organization_id=principal.organization_id,
            subscription_id=principal.subscription_id,
            display_name=display_name,
            email=email,
            phone=phone,
            address=address,
            date_of_birth=date_of_birth,
            occupation=occupation,
            onboarding_stage=onboarding_stage,
            primary_advisor_membership_id=principal.membership_id,
            status=ClientStatus.ACTIVE,
        )
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            await uow.clients.add(client)
            await uow.outbox.enqueue_tuple_upserts(
                organization_id=principal.organization_id,
                aggregate_type="client",
                aggregate_id=client.id,
                tuples=self._client_structural_tuples(client),
            )
            await uow.commit()
            return client

    async def update_client(
        self,
        principal: AuthPrincipal,
        *,
        client_id: UUID,
        display_name: str | None = None,
        email: str | object = UNSET,
        phone: str | object = UNSET,
        address: str | object = UNSET,
        date_of_birth: date | object = UNSET,
        occupation: str | object = UNSET,
        onboarding_stage: OnboardingStage | object = UNSET,
        last_contacted_at: datetime | object = UNSET,
        status: ClientStatus | None = None,
    ) -> Client:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            fetched = await uow.clients.get_by_id(
                principal.organization_id,
                principal.subscription_id,
                client_id,
                for_update=True,
            )
            client = await self._authorizer.require_client_access(
                actor_membership_id=principal.membership_id,
                organization_id=principal.organization_id,
                client=fetched,
                relation="can_edit",
            )

            if display_name is not None:
                client.display_name = display_name.strip()
            if email is not UNSET:
                client.email = str(email).strip().lower() if email else None
            if phone is not UNSET:
                client.phone = str(phone).strip() if phone else None
            if address is not UNSET:
                client.address = str(address).strip() if address else None
            if date_of_birth is not UNSET:
                client.date_of_birth = date_of_birth  # type: ignore[assignment]
            if occupation is not UNSET:
                client.occupation = str(occupation).strip() if occupation else None
            if onboarding_stage is not UNSET:
                client.onboarding_stage = onboarding_stage  # type: ignore[assignment]
            if last_contacted_at is not UNSET:
                client.last_contacted_at = last_contacted_at  # type: ignore[assignment]
            if status is not None:
                if status == ClientStatus.DELETED:
                    raise ValidationDomainError(
                        "Cannot set status='deleted' via update; use DELETE /clients/{client_id}."
                    )
                client.status = status

            client.__post_init__()
            await uow.clients.save(client)
            await uow.commit()
            return client

    async def delete_client(
        self,
        principal: AuthPrincipal,
        *,
        client_id: UUID,
        now: datetime,
    ) -> Client:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            fetched = await uow.clients.get_by_id(
                principal.organization_id,
                principal.subscription_id,
                client_id,
                for_update=True,
            )
            client = await self._authorizer.require_client_access(
                actor_membership_id=principal.membership_id,
                organization_id=principal.organization_id,
                client=fetched,
                relation="can_delete",
            )
            client.soft_delete(now=now)
            await uow.clients.save(client)
            await uow.outbox.enqueue_tuple_revocations(
                organization_id=principal.organization_id,
                aggregate_type="client",
                aggregate_id=client.id,
                tuples=self._client_structural_tuples(client),
            )
            await uow.commit()
            return client

    @staticmethod
    def _client_structural_tuples(client: Client) -> list[AuthzTupleSpec]:
        tuples = [
            AuthzTupleSpec(
                user_key=f"subscription:{client.subscription_id}",
                relation="subscription",
                object_key=f"client:{client.id}",
            )
        ]
        if client.primary_advisor_membership_id is not None:
            tuples.append(
                AuthzTupleSpec(
                    user_key=f"membership:{client.primary_advisor_membership_id}",
                    relation="primary_advisor",
                    object_key=f"client:{client.id}",
                )
            )
        return tuples
