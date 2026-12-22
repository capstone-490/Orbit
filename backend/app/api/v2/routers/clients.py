# AI-generated changes for client chat; existing code retained.
# 50% or more AI-generated code
from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.v2.schemas.clients import (
    ClientChatRequest,
    ClientChatResponse,
    ClientCreateRequest,
    ClientResponse,
    ClientUpdateRequest,
    TimelineItemResponse,
)
from app.dependencies.authentication import AuthPrincipal, get_current_principal
from app.dependencies.uow import (
    get_client_chat_service,
    get_client_service,
    get_clock,
    get_timeline_service,
)
from app.services.client_chat import ClientChatService
from app.services.clients import UNSET, ClientService
from app.services.timeline import TimelineService

router = APIRouter(prefix="/clients", tags=["Clients"])


@router.get("", response_model=list[ClientResponse])
async def list_clients(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: AuthPrincipal = Depends(get_current_principal),
    service: ClientService = Depends(get_client_service),
) -> list[ClientResponse]:
    clients = await service.list_clients(principal, limit=limit, offset=offset)
    return [ClientResponse.model_validate(c) for c in clients]


@router.get("/{client_id}", response_model=ClientResponse)
async def get_client(
    client_id: UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: ClientService = Depends(get_client_service),
) -> ClientResponse:
    client = await service.get_client(principal, client_id=client_id)
    return ClientResponse.model_validate(client)


@router.post("", response_model=ClientResponse, status_code=status.HTTP_201_CREATED)
async def create_client(
    payload: ClientCreateRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: ClientService = Depends(get_client_service),
) -> ClientResponse:
    client = await service.create_client(
        principal,
        display_name=payload.display_name,
        email=str(payload.email) if payload.email is not None else None,
        phone=payload.phone,
        address=payload.address,
        date_of_birth=payload.date_of_birth,
        occupation=payload.occupation,
        onboarding_stage=payload.onboarding_stage,
    )
    return ClientResponse.model_validate(client)


@router.patch("/{client_id}", response_model=ClientResponse)
async def update_client(
    client_id: UUID,
    payload: ClientUpdateRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: ClientService = Depends(get_client_service),
) -> ClientResponse:
    sent = payload.model_fields_set
    client = await service.update_client(
        principal,
        client_id=client_id,
        display_name=payload.display_name if "display_name" in sent else None,
        email=(
            str(payload.email)
            if "email" in sent and payload.email
            else (None if "email" in sent else UNSET)
        ),
        phone=payload.phone if "phone" in sent else UNSET,
        address=payload.address if "address" in sent else UNSET,
        date_of_birth=payload.date_of_birth if "date_of_birth" in sent else UNSET,
        occupation=payload.occupation if "occupation" in sent else UNSET,
        onboarding_stage=(
            payload.onboarding_stage if "onboarding_stage" in sent else UNSET
        ),
        last_contacted_at=(
            payload.last_contacted_at if "last_contacted_at" in sent else UNSET
        ),
        status=payload.status if "status" in sent else None,
    )
    return ClientResponse.model_validate(client)


@router.delete("/{client_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_client(
    client_id: UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: ClientService = Depends(get_client_service),
    now: datetime = Depends(get_clock),
) -> Response:
    await service.delete_client(principal, client_id=client_id, now=now)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{client_id}/chat", response_model=ClientChatResponse)
async def chat_with_client(
    client_id: UUID,
    payload: ClientChatRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: ClientChatService = Depends(get_client_chat_service),
) -> ClientChatResponse:
    answer = await service.answer(
        principal, client_id=client_id, question=payload.question
    )
    return ClientChatResponse(answer=answer)


@router.get("/{client_id}/timeline", response_model=list[TimelineItemResponse])
async def get_client_timeline(
    client_id: UUID,
    type: Literal["all", "meetings", "notes", "tasks"] = Query(default="all"),
    limit: int = Query(default=200, ge=1, le=500),
    principal: AuthPrincipal = Depends(get_current_principal),
    service: TimelineService = Depends(get_timeline_service),
    now: datetime = Depends(get_clock),
) -> list[TimelineItemResponse]:
    items = await service.get_client_timeline(
        principal, client_id=client_id, type_filter=type, limit=limit, now=now
    )
    return [TimelineItemResponse.model_validate(i) for i in items]
