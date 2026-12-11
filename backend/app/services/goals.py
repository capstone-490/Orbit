from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid7

from app.dependencies.authentication import AuthPrincipal
from app.domain.authorization import AbstractAuthorizer, PrimaryAdvisorAuthorizer
from app.domain.entities import ClientGoal, GoalTypeOption
from app.domain.enums import GoalDuration, GoalStatus
from app.domain.exceptions import GoalNotFoundError, ValidationDomainError
from app.domain.uow import AbstractUnitOfWork

OTHER_GOAL_TYPE = "other"
OTHER_GOAL_CATEGORY = "Other"


class GoalService:
    def __init__(
        self,
        uow: AbstractUnitOfWork,
        authorizer: AbstractAuthorizer | None = None,
    ) -> None:
        self._uow = uow
        self._authorizer = authorizer or PrimaryAdvisorAuthorizer()

    async def list_goal_types(self, principal: AuthPrincipal) -> list[GoalTypeOption]:
        async with self._uow as uow:
            await uow.set_tenant_context(
                principal.organization_id,
                actor_id=principal.actor_id,
                actor_type=principal.actor_type,
            )
            return await uow.goals.list_goal_types()

    async def list_for_client(
        self,
        principal: AuthPrincipal,
        *,
        client_id: UUID,
    ) -> list[ClientGoal]:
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
            await self._authorizer.require_client_access(
                actor_membership_id=principal.membership_id,
                organization_id=principal.organization_id,
                client=client,
                relation="can_view",
            )
            return await uow.goals.list_by_client(
                principal.organization_id,
                principal.subscription_id,
                client_id,
            )

    async def create_many(
        self,
        principal: AuthPrincipal,
        *,
        client_id: UUID,
        items: list[tuple[GoalDuration, str | None, str | None]],
    ) -> list[ClientGoal]:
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

            catalog = {
                (opt.code, opt.duration): opt
                for opt in await uow.goals.list_goal_types()
            }

            goals: list[ClientGoal] = []
            for duration, raw_type, raw_name in items:
                normalized_type = (raw_type or "").strip().lower()
                if not normalized_type or normalized_type == OTHER_GOAL_TYPE:
                    name = (raw_name or "").strip()
                    if not name:
                        raise ValidationDomainError(
                            "A description is required for Other goals."
                        )
                    persisted_type: str | None = None
                    category = OTHER_GOAL_CATEGORY
                else:
                    matched = catalog.get((normalized_type, duration))
                    if matched is None:
                        raise ValidationDomainError(
                            "Invalid goal type for the selected duration."
                        )
                    persisted_type = matched.code
                    name = matched.name
                    category = matched.category

                goals.append(
                    ClientGoal(
                        id=uuid7(),
                        organization_id=principal.organization_id,
                        subscription_id=principal.subscription_id,
                        client_id=client_id,
                        name=name,
                        duration=duration,
                        goal_type=persisted_type,
                        category=category,
                        status=GoalStatus.ACTIVE,
                    )
                )

            await uow.goals.add_many(goals)
            await uow.commit()
            return goals

    async def delete_goal(
        self,
        principal: AuthPrincipal,
        *,
        client_id: UUID,
        goal_id: UUID,
        now: datetime,
    ) -> None:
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
            await self._authorizer.require_client_access(
                actor_membership_id=principal.membership_id,
                organization_id=principal.organization_id,
                client=client,
                relation="can_delete",
            )
            goal = await uow.goals.get_by_id(
                principal.organization_id,
                principal.subscription_id,
                client_id,
                goal_id,
                for_update=True,
            )
            if goal is None:
                raise GoalNotFoundError("Financial goal not found.")
            goal.soft_delete(now=now)
            await uow.goals.save(goal)
            await uow.commit()
