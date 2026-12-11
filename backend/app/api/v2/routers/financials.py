# 50% or more Ai-generated code
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.v2.schemas.financials import (
    ActionableIssueResponse,
    FinancialSnapshotCreateRequest,
    FinancialSnapshotDetailResponse,
    FinancialSnapshotMetadataResponse,
    FinancialSnapshotReplaceRequest,
    FinancialSummaryResponse,
    FinancialSummaryUpsertRequest,
)
from app.dependencies.authentication import AuthPrincipal, get_current_principal
from app.dependencies.uow import get_clock, get_financial_snapshot_service
from app.services.financial_snapshots import UNSET, FinancialSnapshotService

router = APIRouter(prefix="/clients/{client_id}", tags=["Client Financials"])


@router.get("/financial-summary", response_model=FinancialSummaryResponse | None)
async def get_client_financial_summary(
    client_id: UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: FinancialSnapshotService = Depends(get_financial_snapshot_service),
) -> FinancialSummaryResponse | None:
    summary = await service.get_summary(principal, client_id=client_id)
    return FinancialSummaryResponse.model_validate(summary) if summary else None


@router.put("/financial-summary", response_model=FinancialSummaryResponse)
async def upsert_client_financial_summary(
    client_id: UUID,
    payload: FinancialSummaryUpsertRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: FinancialSnapshotService = Depends(get_financial_snapshot_service),
) -> FinancialSummaryResponse:
    sent = payload.model_fields_set
    summary = await service.upsert_summary(
        principal,
        client_id=client_id,
        annual_income=payload.annual_income if "annual_income" in sent else UNSET,
        risk_tolerance=payload.risk_tolerance if "risk_tolerance" in sent else UNSET,
        target_retirement_age=(
            payload.target_retirement_age if "target_retirement_age" in sent else UNSET
        ),
    )
    return FinancialSummaryResponse.model_validate(summary)


@router.get(
    "/financial-snapshots",
    response_model=list[FinancialSnapshotMetadataResponse],
)
async def list_client_financial_snapshots(
    client_id: UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: AuthPrincipal = Depends(get_current_principal),
    service: FinancialSnapshotService = Depends(get_financial_snapshot_service),
) -> list[FinancialSnapshotMetadataResponse]:
    snapshots = await service.list_snapshots(
        principal, client_id=client_id, limit=limit, offset=offset
    )
    return [FinancialSnapshotMetadataResponse.model_validate(s) for s in snapshots]


@router.post(
    "/financial-snapshots",
    response_model=FinancialSnapshotDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_client_financial_snapshot(
    client_id: UUID,
    payload: FinancialSnapshotCreateRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: FinancialSnapshotService = Depends(get_financial_snapshot_service),
    now: datetime = Depends(get_clock),
) -> FinancialSnapshotDetailResponse:
    data = await service.create_draft_snapshot(
        principal,
        client_id=client_id,
        as_of_date=payload.as_of_date,
        label=payload.label,
        annual_income=payload.annual_income,
        risk_tolerance=payload.risk_tolerance,
        target_retirement_age=payload.target_retirement_age,
        clone_from_latest=payload.clone_from_latest,
        expenses_input=(
            [(e.description, e.amount, e.frequency) for e in payload.expenses]
            if payload.expenses is not None
            else None
        ),
        incomes_input=(
            [(i.description, i.amount, i.frequency) for i in payload.incomes]
            if payload.incomes is not None
            else None
        ),
        assets_input=(
            [(a.description, a.value) for a in payload.assets]
            if payload.assets is not None
            else None
        ),
        debts_input=(
            [(d.description, d.balance, d.interest_rate) for d in payload.debts]
            if payload.debts is not None
            else None
        ),
        now=now,
    )
    return FinancialSnapshotDetailResponse.model_validate(data)


@router.get(
    "/financial-snapshots/latest",
    response_model=FinancialSnapshotDetailResponse,
)
async def get_latest_client_financial_snapshot(
    client_id: UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: FinancialSnapshotService = Depends(get_financial_snapshot_service),
) -> FinancialSnapshotDetailResponse:
    data = await service.get_latest_snapshot(principal, client_id=client_id)
    return FinancialSnapshotDetailResponse.model_validate(data)


@router.get(
    "/financial-snapshots/{snapshot_id}",
    response_model=FinancialSnapshotDetailResponse,
)
async def get_client_financial_snapshot(
    client_id: UUID,
    snapshot_id: UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: FinancialSnapshotService = Depends(get_financial_snapshot_service),
) -> FinancialSnapshotDetailResponse:
    data = await service.get_snapshot(
        principal, client_id=client_id, snapshot_id=snapshot_id
    )
    return FinancialSnapshotDetailResponse.model_validate(data)


@router.put(
    "/financial-snapshots/{snapshot_id}",
    response_model=FinancialSnapshotDetailResponse,
)
async def replace_client_financial_snapshot(
    client_id: UUID,
    snapshot_id: UUID,
    payload: FinancialSnapshotReplaceRequest,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: FinancialSnapshotService = Depends(get_financial_snapshot_service),
    now: datetime = Depends(get_clock),
) -> FinancialSnapshotDetailResponse:
    sent = payload.model_fields_set
    data = await service.replace_draft_snapshot(
        principal,
        client_id=client_id,
        snapshot_id=snapshot_id,
        as_of_date=payload.as_of_date if "as_of_date" in sent else None,
        label=payload.label if "label" in sent else UNSET,
        annual_income=payload.annual_income if "annual_income" in sent else UNSET,
        risk_tolerance=payload.risk_tolerance if "risk_tolerance" in sent else UNSET,
        target_retirement_age=(
            payload.target_retirement_age if "target_retirement_age" in sent else UNSET
        ),
        expenses_input=[
            (e.description, e.amount, e.frequency) for e in payload.expenses
        ],
        incomes_input=[(i.description, i.amount, i.frequency) for i in payload.incomes],
        assets_input=[(a.description, a.value) for a in payload.assets],
        debts_input=[
            (d.description, d.balance, d.interest_rate) for d in payload.debts
        ],
        now=now,
    )
    return FinancialSnapshotDetailResponse.model_validate(data)


@router.post(
    "/financial-snapshots/{snapshot_id}/finalize",
    response_model=FinancialSnapshotDetailResponse,
)
async def finalize_client_financial_snapshot(
    client_id: UUID,
    snapshot_id: UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: FinancialSnapshotService = Depends(get_financial_snapshot_service),
    now: datetime = Depends(get_clock),
) -> FinancialSnapshotDetailResponse:
    data = await service.finalize_snapshot(
        principal, client_id=client_id, snapshot_id=snapshot_id, now=now
    )
    return FinancialSnapshotDetailResponse.model_validate(data)


@router.delete(
    "/financial-snapshots/{snapshot_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_client_financial_snapshot(
    client_id: UUID,
    snapshot_id: UUID,
    principal: AuthPrincipal = Depends(get_current_principal),
    service: FinancialSnapshotService = Depends(get_financial_snapshot_service),
    now: datetime = Depends(get_clock),
) -> Response:
    await service.delete_snapshot(
        principal, client_id=client_id, snapshot_id=snapshot_id, now=now
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/actionable-issues", response_model=list[ActionableIssueResponse])
async def get_client_actionable_issues(
    client_id: UUID,
    snapshot_id: UUID | None = Query(
        default=None,
        description="Optional historical snapshot ID; defaults to the client's latest snapshot.",
    ),
    principal: AuthPrincipal = Depends(get_current_principal),
    service: FinancialSnapshotService = Depends(get_financial_snapshot_service),
) -> list[dict]:
    return await service.get_actionable_issues(
        principal, client_id=client_id, snapshot_id=snapshot_id
    )
