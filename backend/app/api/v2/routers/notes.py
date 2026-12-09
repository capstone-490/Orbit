# 50% or more AI-generated code
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.v2.schemas.notes import (
    NoteCreateRequest,
    NoteHistoryResponse,
    NoteResponse,
    NoteUpdateRequest,
)
from app.dependencies.authentication import AuthPrincipal, get_current_principal
from app.dependencies.uow import get_clock, get_note_service
from app.services.notes import NoteService

router = APIRouter(tags=["Notes"])


@router.get("/clients/{client_id}/notes", response_model=list[NoteResponse])
async def list_client_notes(
    client_id: UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: AuthPrincipal = Depends(get_current_principal),
    service: NoteService = Depends(get_note_service),
) -> list[NoteResponse]:
    notes = await service.list_client_notes(
        principal, client_id=client_id, limit=limit, offset=offset
    )
    return [NoteResponse.model_validate(n) for n in notes]


@router.get("/notes/{note_id}/history", response_model=list[NoteHistoryResponse])
async def list_note_history(
    note_id: UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: NoteService = Depends(get_note_service),
) -> list[NoteHistoryResponse]:
    entries = await service.list_note_history(principal, note_id=note_id)
    return [NoteHistoryResponse.model_validate(entry) for entry in entries]


@router.post(
    "/clients/{client_id}/notes",
    response_model=NoteResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_client_note(
    client_id: UUID,
    payload: NoteCreateRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: NoteService = Depends(get_note_service),
) -> NoteResponse:
    note = await service.create_note(
        principal,
        client_id=client_id,
        title=payload.title,
        content=payload.content,
    )
    return NoteResponse.model_validate(note)


@router.get("/notes/{note_id}", response_model=NoteResponse)
async def get_note(
    note_id: UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: NoteService = Depends(get_note_service),
) -> NoteResponse:
    note = await service.get_note(principal, note_id=note_id)
    return NoteResponse.model_validate(note)


@router.patch("/notes/{note_id}", response_model=NoteResponse)
async def update_note(
    note_id: UUID,
    payload: NoteUpdateRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: NoteService = Depends(get_note_service),
    now: datetime = Depends(get_clock),
) -> NoteResponse:
    sent = payload.model_fields_set
    note = await service.update_note(
        principal,
        note_id=note_id,
        title=payload.title if "title" in sent else None,
        content=payload.content if "content" in sent else None,
        now=now,
    )
    return NoteResponse.model_validate(note)


@router.delete("/notes/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_note(
    note_id: UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: NoteService = Depends(get_note_service),
    now: datetime = Depends(get_clock),
) -> Response:
    await service.delete_note(principal, note_id=note_id, now=now)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
