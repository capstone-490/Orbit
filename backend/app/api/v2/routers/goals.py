from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status

from app.api.v2.schemas.goals import GoalResponse, GoalsCreateRequest, GoalTypeResponse
from app.dependencies.authentication import AuthPrincipal, get_current_principal
from app.dependencies.uow import get_clock, get_goal_service
from app.services.goals import GoalService

router = APIRouter(tags=["Goals"])


@router.get("/goals/types", response_model=list[GoalTypeResponse])
async def list_goal_types(
    principal: AuthPrincipal = Depends(get_current_principal),
    service: GoalService = Depends(get_goal_service),
) -> list[GoalTypeResponse]:
    options = await service.list_goal_types(principal)
    return [GoalTypeResponse.model_validate(opt) for opt in options]


@router.get("/clients/{client_id}/goals", response_model=list[GoalResponse])
async def list_client_goals(
    client_id: UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: GoalService = Depends(get_goal_service),
) -> list[GoalResponse]:
    goals = await service.list_for_client(principal, client_id=client_id)
    return [GoalResponse.model_validate(g) for g in goals]


@router.post(
    "/clients/{client_id}/goals",
    response_model=list[GoalResponse],
    status_code=status.HTTP_201_CREATED,
)
async def create_client_goals(
    client_id: UUID,
    payload: GoalsCreateRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: GoalService = Depends(get_goal_service),
) -> list[GoalResponse]:
    goals = await service.create_many(
        principal,
        client_id=client_id,
        items=[(item.duration, item.goal_type, item.name) for item in payload.goals],
    )
    return [GoalResponse.model_validate(g) for g in goals]


@router.delete(
    "/clients/{client_id}/goals/{goal_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_client_goal(
    client_id: UUID,
    goal_id: UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: GoalService = Depends(get_goal_service),
    now: datetime = Depends(get_clock),
) -> Response:
    await service.delete_goal(
        principal,
        client_id=client_id,
        goal_id=goal_id,
        now=now,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
