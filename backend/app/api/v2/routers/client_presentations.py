from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.v2.schemas.client_presentations import (
    ClientPresentationResponse,
    ClientPresentationStatusResponse,
    ClientPresentationStatusUpdate,
)
from app.dependencies.authentication import AuthPrincipal, get_current_principal
from app.dependencies.uow import get_client_presentation_service
from app.services.client_presentations import ClientPresentationService

router = APIRouter(tags=["Client presentations"])


@router.get(
    "/clients/{client_id}/presentations",
    response_model=list[ClientPresentationResponse],
)
async def list_client_presentations(
    client_id: UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: ClientPresentationService = Depends(get_client_presentation_service),
) -> list[ClientPresentationResponse]:
    presentations = await service.list_for_client(principal, client_id=client_id)
    return [ClientPresentationResponse.model_validate(item) for item in presentations]


@router.put(
    "/clients/{client_id}/presentations/{presentation_slug}",
    response_model=ClientPresentationStatusResponse,
)
async def update_client_presentation_status(
    client_id: UUID,
    presentation_slug: str,
    update: ClientPresentationStatusUpdate,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: ClientPresentationService = Depends(get_client_presentation_service),
) -> ClientPresentationStatusResponse:
    updated = await service.update_status(
        principal,
        client_id=client_id,
        presentation_slug=presentation_slug,
        status=update.status,
    )
    return ClientPresentationStatusResponse.model_validate(updated)
