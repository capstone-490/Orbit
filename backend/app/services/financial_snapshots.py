# 50% or more Ai-generated code
from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid7

from app.dependencies.authentication import AuthPrincipal
from app.domain.authorization import AbstractAuthorizer, PrimaryAdvisorAuthorizer
from app.domain.entities import (
    ClientAsset,
    ClientDebt,
    ClientExpense,
    ClientFinancialSnapshot,
    ClientFinancialSummary,
    ClientIncome,
)
from app.domain.enums import CashFlowFrequency, FinancialSnapshotStatus, RiskTolerance
from app.domain.exceptions import (
    DraftSnapshotAlreadyExistsError,
    FinancialSnapshotNotFoundError,
)
from app.domain.structs import (
    FinancialSnapshotBundle,
    FinancialSnapshotTotals,
    PeriodTotals,
)
from app.domain.uow import AbstractUnitOfWork
from app.services.actionable_issues import calculate_actionable_issues

UNSET = object()

_ANNUAL_MULTIPLIERS: dict[CashFlowFrequency, Decimal] = {
    CashFlowFrequency.WEEKLY: Decimal(52),
    CashFlowFrequency.MONTHLY: Decimal(12),
    CashFlowFrequency.ANNUALLY: Decimal(1),
}
_TWO_DP = Decimal("0.01")


def _period_totals(annual: Decimal) -> PeriodTotals:
    return PeriodTotals(
        weekly_total=(annual / Decimal(52)).quantize(_TWO_DP),
        monthly_total=(annual / Decimal(12)).quantize(_TWO_DP),
        annual_total=annual.quantize(_TWO_DP),
    )


def compute_snapshot_totals(
    *,
    expenses: Sequence[ClientExpense],
    incomes: Sequence[ClientIncome],
    assets: Sequence[ClientAsset],
    debts: Sequence[ClientDebt],
) -> FinancialSnapshotTotals:
    expense_annual = sum(
        (item.amount * _ANNUAL_MULTIPLIERS[item.frequency] for item in expenses),
        Decimal(0),
    )
    income_annual = sum(
        (item.amount * _ANNUAL_MULTIPLIERS[item.frequency] for item in incomes),
        Decimal(0),
    )
    assets_total = sum((item.value for item in assets), Decimal(0)).quantize(_TWO_DP)
    debts_total = sum((item.balance for item in debts), Decimal(0)).quantize(_TWO_DP)

    return FinancialSnapshotTotals(
        expenses=_period_totals(expense_annual),
        income=_period_totals(income_annual),
        revenue=_period_totals(income_annual - expense_annual),
        assets_total=assets_total,
        debts_total=debts_total,
        net_worth=(assets_total - debts_total).quantize(_TWO_DP),
    )


class FinancialSnapshotService:
    def __init__(
        self,
        uow: AbstractUnitOfWork,
        authorizer: AbstractAuthorizer | None = None,
    ) -> None:
        self._uow = uow
        self._authorizer = authorizer or PrimaryAdvisorAuthorizer()

    # Client Financial Summary

    async def get_summary(
        self, principal: AuthPrincipal, *, client_id: UUID
    ) -> ClientFinancialSummary | None:
        async with self._uow as uow:
            await self._require_client(uow, principal, client_id, relation="can_view")
            return await uow.financials.get_active_summary(
                principal.organization_id, principal.subscription_id, client_id
            )

    async def upsert_summary(
        self,
        principal: AuthPrincipal,
        *,
        client_id: UUID,
        annual_income: Decimal | None | object = UNSET,
        risk_tolerance: RiskTolerance | None | object = UNSET,
        target_retirement_age: int | None | object = UNSET,
    ) -> ClientFinancialSummary:
        async with self._uow as uow:
            await self._require_client(
                uow, principal, client_id, relation="can_edit", for_update=True
            )
            current = await uow.financials.get_active_summary(
                principal.organization_id,
                principal.subscription_id,
                client_id,
                for_update=True,
            )
            summary = current or ClientFinancialSummary(
                id=uuid7(),
                organization_id=principal.organization_id,
                subscription_id=principal.subscription_id,
                client_id=client_id,
            )
            if annual_income is not UNSET:
                summary.annual_income = annual_income  # type: ignore[assignment]
            if risk_tolerance is not UNSET:
                summary.risk_tolerance = risk_tolerance  # type: ignore[assignment]
            if target_retirement_age is not UNSET:
                summary.target_retirement_age = target_retirement_age  # type: ignore[assignment]
            summary.__post_init__()
            await uow.financials.upsert_summary(summary)
            await uow.commit()
            return summary

    # Snapshot History & Lifecycle

    async def list_snapshots(
        self,
        principal: AuthPrincipal,
        *,
        client_id: UUID,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ClientFinancialSnapshot]:
        async with self._uow as uow:
            await self._require_client(uow, principal, client_id, relation="can_view")
            return await uow.financials.list_snapshots_by_client(
                principal.organization_id,
                principal.subscription_id,
                client_id,
                limit=limit,
                offset=offset,
            )

    async def get_latest_snapshot(
        self, principal: AuthPrincipal, *, client_id: UUID
    ) -> FinancialSnapshotBundle:
        async with self._uow as uow:
            await self._require_client(uow, principal, client_id, relation="can_view")
            snapshot = await uow.financials.get_latest_snapshot(
                principal.organization_id, principal.subscription_id, client_id
            )
            if snapshot is None:
                raise FinancialSnapshotNotFoundError(
                    "Client has no financial snapshots yet."
                )
            return await self._load_bundle(uow, snapshot)

    async def get_snapshot(
        self,
        principal: AuthPrincipal,
        *,
        client_id: UUID,
        snapshot_id: UUID,
    ) -> FinancialSnapshotBundle:
        async with self._uow as uow:
            await self._require_client(uow, principal, client_id, relation="can_view")
            snapshot = await uow.financials.get_snapshot_by_id(
                principal.organization_id,
                principal.subscription_id,
                client_id,
                snapshot_id,
            )
            if snapshot is None:
                raise FinancialSnapshotNotFoundError("Financial snapshot not found.")
            return await self._load_bundle(uow, snapshot)

    async def create_draft_snapshot(
        self,
        principal: AuthPrincipal,
        *,
        client_id: UUID,
        as_of_date: date | None = None,
        label: str | None = None,
        annual_income: Decimal | None = None,
        risk_tolerance: RiskTolerance | None = None,
        target_retirement_age: int | None = None,
        clone_from_latest: bool = False,
        expenses_input: list[tuple[str, Decimal, CashFlowFrequency]] | None = None,
        incomes_input: list[tuple[str, Decimal, CashFlowFrequency]] | None = None,
        assets_input: list[tuple[str, Decimal]] | None = None,
        debts_input: list[tuple[str, Decimal, Decimal]] | None = None,
        now: datetime,
    ) -> FinancialSnapshotBundle:
        async with self._uow as uow:
            await self._require_client(
                uow, principal, client_id, relation="can_edit", for_update=True
            )
            existing_draft = await uow.financials.get_active_draft(
                principal.organization_id,
                principal.subscription_id,
                client_id,
                for_update=True,
            )
            if existing_draft is not None:
                raise DraftSnapshotAlreadyExistsError(
                    "Client already has an active draft financial snapshot."
                )

            latest = (
                await uow.financials.get_latest_snapshot(
                    principal.organization_id, principal.subscription_id, client_id
                )
                if clone_from_latest
                else None
            )
            summary = await uow.financials.get_active_summary(
                principal.organization_id, principal.subscription_id, client_id
            )

            next_version = await uow.financials.get_next_version_number(
                principal.organization_id, principal.subscription_id, client_id
            )
            snapshot = ClientFinancialSnapshot(
                id=uuid7(),
                organization_id=principal.organization_id,
                subscription_id=principal.subscription_id,
                client_id=client_id,
                version_number=next_version,
                as_of_date=as_of_date or now.date(),
                label=label,
                annual_income=(
                    annual_income
                    if annual_income is not None
                    else (summary.annual_income if summary else None)
                ),
                risk_tolerance=(
                    risk_tolerance
                    if risk_tolerance is not None
                    else (summary.risk_tolerance if summary else None)
                ),
                target_retirement_age=(
                    target_retirement_age
                    if target_retirement_age is not None
                    else (summary.target_retirement_age if summary else None)
                ),
                created_by_membership_id=principal.membership_id,
                status=FinancialSnapshotStatus.DRAFT,
            )
            await uow.financials.add_snapshot(snapshot)

            if clone_from_latest and latest is not None and expenses_input is None:
                (
                    prev_exp,
                    prev_inc,
                    prev_ass,
                    prev_deb,
                ) = await uow.financials.get_snapshot_items(
                    principal.organization_id,
                    principal.subscription_id,
                    client_id,
                    latest.id,
                )
                expenses_input = [
                    (x.description, x.amount, x.frequency) for x in prev_exp
                ]
                incomes_input = [
                    (x.description, x.amount, x.frequency) for x in prev_inc
                ]
                assets_input = [(x.description, x.value) for x in prev_ass]
                debts_input = [
                    (x.description, x.balance, x.interest_rate) for x in prev_deb
                ]

            expenses, incomes, assets, debts = self._build_items(
                snapshot=snapshot,
                expenses_input=expenses_input or [],
                incomes_input=incomes_input or [],
                assets_input=assets_input or [],
                debts_input=debts_input or [],
            )
            if expenses or incomes or assets or debts:
                await uow.financials.replace_draft_items(
                    organization_id=snapshot.organization_id,
                    subscription_id=snapshot.subscription_id,
                    client_id=snapshot.client_id,
                    snapshot_id=snapshot.id,
                    expenses=expenses,
                    incomes=incomes,
                    assets=assets,
                    debts=debts,
                    now=now,
                )

            await uow.commit()
            return FinancialSnapshotBundle(
                snapshot=snapshot,
                expenses=tuple(expenses),
                incomes=tuple(incomes),
                assets=tuple(assets),
                debts=tuple(debts),
                totals=compute_snapshot_totals(
                    expenses=expenses, incomes=incomes, assets=assets, debts=debts
                ),
            )

    async def replace_draft_snapshot(
        self,
        principal: AuthPrincipal,
        *,
        client_id: UUID,
        snapshot_id: UUID,
        as_of_date: date | None = None,
        label: str | None | object = UNSET,
        annual_income: Decimal | None | object = UNSET,
        risk_tolerance: RiskTolerance | None | object = UNSET,
        target_retirement_age: int | None | object = UNSET,
        expenses_input: list[tuple[str, Decimal, CashFlowFrequency]],
        incomes_input: list[tuple[str, Decimal, CashFlowFrequency]],
        assets_input: list[tuple[str, Decimal]],
        debts_input: list[tuple[str, Decimal, Decimal]],
        now: datetime,
    ) -> FinancialSnapshotBundle:
        async with self._uow as uow:
            await self._require_client(uow, principal, client_id, relation="can_edit")
            snapshot = await uow.financials.get_snapshot_by_id(
                principal.organization_id,
                principal.subscription_id,
                client_id,
                snapshot_id,
                for_update=True,
            )
            if snapshot is None:
                raise FinancialSnapshotNotFoundError("Financial snapshot not found.")
            snapshot.ensure_editable()

            if as_of_date is not None:
                snapshot.as_of_date = as_of_date
            if label is not UNSET:
                snapshot.label = label  # type: ignore[assignment]
            if annual_income is not UNSET:
                snapshot.annual_income = annual_income  # type: ignore[assignment]
            if risk_tolerance is not UNSET:
                snapshot.risk_tolerance = risk_tolerance  # type: ignore[assignment]
            if target_retirement_age is not UNSET:
                snapshot.target_retirement_age = target_retirement_age  # type: ignore[assignment]
            snapshot.__post_init__()

            expenses, incomes, assets, debts = self._build_items(
                snapshot=snapshot,
                expenses_input=expenses_input,
                incomes_input=incomes_input,
                assets_input=assets_input,
                debts_input=debts_input,
            )
            await uow.financials.save_snapshot(snapshot)
            await uow.financials.replace_draft_items(
                organization_id=snapshot.organization_id,
                subscription_id=snapshot.subscription_id,
                client_id=snapshot.client_id,
                snapshot_id=snapshot.id,
                expenses=expenses,
                incomes=incomes,
                assets=assets,
                debts=debts,
                now=now,
            )
            await uow.commit()
            return FinancialSnapshotBundle(
                snapshot=snapshot,
                expenses=tuple(expenses),
                incomes=tuple(incomes),
                assets=tuple(assets),
                debts=tuple(debts),
                totals=compute_snapshot_totals(
                    expenses=expenses, incomes=incomes, assets=assets, debts=debts
                ),
            )

    async def finalize_snapshot(
        self,
        principal: AuthPrincipal,
        *,
        client_id: UUID,
        snapshot_id: UUID,
        now: datetime,
    ) -> FinancialSnapshotBundle:
        async with self._uow as uow:
            await self._require_client(uow, principal, client_id, relation="can_edit")
            snapshot = await uow.financials.get_snapshot_by_id(
                principal.organization_id,
                principal.subscription_id,
                client_id,
                snapshot_id,
                for_update=True,
            )
            if snapshot is None:
                raise FinancialSnapshotNotFoundError("Financial snapshot not found.")

            snapshot.finalize(now=now)
            await uow.financials.save_snapshot(snapshot)

            # Keep client_financial_summaries aligned with the newly finalized snapshot
            if (
                snapshot.annual_income is not None
                or snapshot.risk_tolerance is not None
                or snapshot.target_retirement_age is not None
            ):
                current_summary = await uow.financials.get_active_summary(
                    principal.organization_id,
                    principal.subscription_id,
                    client_id,
                    for_update=True,
                )
                summary = current_summary or ClientFinancialSummary(
                    id=uuid7(),
                    organization_id=principal.organization_id,
                    subscription_id=principal.subscription_id,
                    client_id=client_id,
                )
                if snapshot.annual_income is not None:
                    summary.annual_income = snapshot.annual_income
                if snapshot.risk_tolerance is not None:
                    summary.risk_tolerance = snapshot.risk_tolerance
                if snapshot.target_retirement_age is not None:
                    summary.target_retirement_age = snapshot.target_retirement_age
                await uow.financials.upsert_summary(summary)

            bundle = await self._load_bundle(uow, snapshot)
            await uow.commit()
            return bundle

    async def delete_snapshot(
        self,
        principal: AuthPrincipal,
        *,
        client_id: UUID,
        snapshot_id: UUID,
        now: datetime,
    ) -> None:
        async with self._uow as uow:
            await self._require_client(uow, principal, client_id, relation="can_delete")
            snapshot = await uow.financials.get_snapshot_by_id(
                principal.organization_id,
                principal.subscription_id,
                client_id,
                snapshot_id,
                for_update=True,
            )
            if snapshot is None:
                raise FinancialSnapshotNotFoundError("Financial snapshot not found.")

            # Save parent as 'deleted' BEFORE soft-deleting items so
            # prevent_finalized_snapshot_item_mutation() permits cascading soft-delete.
            snapshot.soft_delete(now=now)
            await uow.financials.save_snapshot(snapshot)
            await uow.financials.soft_delete_snapshot_items(
                organization_id=snapshot.organization_id,
                subscription_id=snapshot.subscription_id,
                client_id=snapshot.client_id,
                snapshot_id=snapshot.id,
                now=now,
            )
            await uow.commit()

    async def get_actionable_issues(
        self,
        principal: AuthPrincipal,
        *,
        client_id: UUID,
        snapshot_id: UUID | None = None,
    ) -> list[dict[str, Any]]:
        async with self._uow as uow:
            await self._require_client(uow, principal, client_id, relation="can_view")
            if snapshot_id is not None:
                snapshot = await uow.financials.get_snapshot_by_id(
                    principal.organization_id,
                    principal.subscription_id,
                    client_id,
                    snapshot_id,
                )
                if snapshot is None:
                    raise FinancialSnapshotNotFoundError(
                        "Financial snapshot not found."
                    )
            else:
                snapshot = await uow.financials.get_latest_snapshot(
                    principal.organization_id, principal.subscription_id, client_id
                )
                if snapshot is None:
                    return []
            bundle = await self._load_bundle(uow, snapshot)
        return calculate_actionable_issues(bundle.to_actionable_snapshot_dict())

    async def _require_client(
        self,
        uow: AbstractUnitOfWork,
        principal: AuthPrincipal,
        client_id: UUID,
        *,
        relation: str,
        for_update: bool = False,
    ) -> None:
        await uow.set_tenant_context(
            principal.organization_id,
            actor_id=principal.actor_id,
            actor_type=principal.actor_type,
        )
        client = await uow.clients.get_by_id(
            principal.organization_id,
            principal.subscription_id,
            client_id,
            for_update=for_update,
        )
        await self._authorizer.require_client_access(
            actor_membership_id=principal.membership_id,
            organization_id=principal.organization_id,
            client=client,
            relation=relation,
        )

    @staticmethod
    async def _load_bundle(
        uow: AbstractUnitOfWork, snapshot: ClientFinancialSnapshot
    ) -> FinancialSnapshotBundle:
        expenses, incomes, assets, debts = await uow.financials.get_snapshot_items(
            snapshot.organization_id,
            snapshot.subscription_id,
            snapshot.client_id,
            snapshot.id,
        )
        return FinancialSnapshotBundle(
            snapshot=snapshot,
            expenses=tuple(expenses),
            incomes=tuple(incomes),
            assets=tuple(assets),
            debts=tuple(debts),
            totals=compute_snapshot_totals(
                expenses=expenses, incomes=incomes, assets=assets, debts=debts
            ),
        )

    @staticmethod
    def _build_items(
        *,
        snapshot: ClientFinancialSnapshot,
        expenses_input: list[tuple[str, Decimal, CashFlowFrequency]],
        incomes_input: list[tuple[str, Decimal, CashFlowFrequency]],
        assets_input: list[tuple[str, Decimal]],
        debts_input: list[tuple[str, Decimal, Decimal]],
    ) -> tuple[
        list[ClientExpense],
        list[ClientIncome],
        list[ClientAsset],
        list[ClientDebt],
    ]:
        expenses = [
            ClientExpense(
                id=uuid7(),
                organization_id=snapshot.organization_id,
                subscription_id=snapshot.subscription_id,
                client_id=snapshot.client_id,
                snapshot_id=snapshot.id,
                description=desc,
                amount=amt,
                frequency=freq,
            )
            for desc, amt, freq in expenses_input
        ]
        incomes = [
            ClientIncome(
                id=uuid7(),
                organization_id=snapshot.organization_id,
                subscription_id=snapshot.subscription_id,
                client_id=snapshot.client_id,
                snapshot_id=snapshot.id,
                description=desc,
                amount=amt,
                frequency=freq,
            )
            for desc, amt, freq in incomes_input
        ]
        assets = [
            ClientAsset(
                id=uuid7(),
                organization_id=snapshot.organization_id,
                subscription_id=snapshot.subscription_id,
                client_id=snapshot.client_id,
                snapshot_id=snapshot.id,
                description=desc,
                value=val,
            )
            for desc, val in assets_input
        ]
        debts = [
            ClientDebt(
                id=uuid7(),
                organization_id=snapshot.organization_id,
                subscription_id=snapshot.subscription_id,
                client_id=snapshot.client_id,
                snapshot_id=snapshot.id,
                description=desc,
                balance=bal,
                interest_rate=rate,
            )
            for desc, bal, rate in debts_input
        ]
        return expenses, incomes, assets, debts
