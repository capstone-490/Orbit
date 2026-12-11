# Below 50% Ai-generated code
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status

from app.api.v2.schemas.protection_needs import (
    ProtectionNeedResponse,
    ProtectionNeedsCreateRequest,
    ProtectionNeedUpdateRequest,
)
from app.dependencies.authentication import AuthPrincipal, get_current_principal
from app.dependencies.uow import get_clock, get_protection_need_service
from app.services.protection_needs import ProtectionNeedService

router = APIRouter(
    prefix="/clients/{client_id}/protection-needs",
    tags=["Protection Needs"],
)


@router.get("", response_model=list[ProtectionNeedResponse])
async def list_client_protection_needs(
    client_id: UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: ProtectionNeedService = Depends(get_protection_need_service),
) -> list[ProtectionNeedResponse]:
    needs = await service.list_for_client(principal, client_id=client_id)
    return [ProtectionNeedResponse.model_validate(n) for n in needs]


@router.post(
    "",
    response_model=list[ProtectionNeedResponse],
    status_code=status.HTTP_201_CREATED,
)
async def create_client_protection_needs(
    client_id: UUID,
    payload: ProtectionNeedsCreateRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: ProtectionNeedService = Depends(get_protection_need_service),
) -> list[ProtectionNeedResponse]:
    needs = await service.create_many(
        principal,
        client_id=client_id,
        items=[
            (item.need_type, item.amount, item.is_secured)
            for item in payload.protection_needs
        ],
    )
    return [ProtectionNeedResponse.model_validate(n) for n in needs]


@router.patch("/{need_id}", response_model=ProtectionNeedResponse)
async def update_client_protection_need(
    client_id: UUID,
    need_id: UUID,
    payload: ProtectionNeedUpdateRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: ProtectionNeedService = Depends(get_protection_need_service),
) -> ProtectionNeedResponse:
    sent = payload.model_fields_set
    need = await service.update_need(
        principal,
        client_id=client_id,
        need_id=need_id,
        need_type=payload.need_type if "need_type" in sent else None,
        amount=payload.amount if "amount" in sent else None,
        is_secured=payload.is_secured if "is_secured" in sent else None,
    )
    return ProtectionNeedResponse.model_validate(need)


@router.delete("/{need_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_client_protection_need(
    client_id: UUID,
    need_id: UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: ProtectionNeedService = Depends(get_protection_need_service),
    now: datetime = Depends(get_clock),
) -> Response:
    await service.delete_need(principal, client_id=client_id, need_id=need_id, now=now)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
