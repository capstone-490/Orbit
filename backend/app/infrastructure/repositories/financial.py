# 50% or more Ai-generated code
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import RowMapping, func, insert, select, update
from sqlalchemy.exc import DBAPIError

from app.domain.entities import (
    ClientAsset,
    ClientDebt,
    ClientExpense,
    ClientFinancialSnapshot,
    ClientFinancialSummary,
    ClientIncome,
)
from app.domain.enums import (
    CashFlowFrequency,
    FinancialSnapshotStatus,
    RecordStatus,
    RiskTolerance,
)
from app.domain.exceptions import DraftSnapshotAlreadyExistsError
from app.domain.repositories import AbstractFinancialRepository
from app.infrastructure.repositories.helpers import (
    BaseSqlAlchemyRepository,
    _is_unique_violation,
    active_subscription_select,
    enum_or_none,
    subscription_pk_where,
)
from app.infrastructure.tables import client_assets_table as ca
from app.infrastructure.tables import client_debts_table as cd
from app.infrastructure.tables import client_expenses_table as ce
from app.infrastructure.tables import client_financial_snapshots_table as cfs
from app.infrastructure.tables import client_financial_summaries_table as cfsum
from app.infrastructure.tables import client_incomes_table as ci


class SqlAlchemyFinancialRepository(
    BaseSqlAlchemyRepository, AbstractFinancialRepository
):
    async def get_active_summary(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
        *,
        for_update: bool = False,
    ) -> ClientFinancialSummary | None:
        stmt = active_subscription_select(
            cfsum, organization_id, subscription_id
        ).where(cfsum.c.client_id == client_id)
        if for_update:
            stmt = stmt.with_for_update()
        row = await self._first(stmt)
        return self._row_to_summary(row) if row is not None else None

    async def upsert_summary(self, summary: ClientFinancialSummary) -> None:
        existing = await self.get_active_summary(
            summary.organization_id,
            summary.subscription_id,
            summary.client_id,
            for_update=True,
        )
        if existing is not None:
            update_stmt = (
                update(cfsum)
                .where(
                    subscription_pk_where(
                        cfsum,
                        summary.organization_id,
                        summary.subscription_id,
                        existing.id,
                    )
                )
                .values(
                    annual_income=summary.annual_income,
                    risk_tolerance=(
                        summary.risk_tolerance.value
                        if summary.risk_tolerance is not None
                        else None
                    ),
                    target_retirement_age=summary.target_retirement_age,
                )
                .returning(cfsum.c.id, cfsum.c.created_at, cfsum.c.updated_at)
            )
            row = await self._one(update_stmt)
        else:
            insert_stmt = (
                insert(cfsum)
                .values(
                    id=summary.id,
                    organization_id=summary.organization_id,
                    subscription_id=summary.subscription_id,
                    client_id=summary.client_id,
                    annual_income=summary.annual_income,
                    risk_tolerance=(
                        summary.risk_tolerance.value
                        if summary.risk_tolerance is not None
                        else None
                    ),
                    target_retirement_age=summary.target_retirement_age,
                    status=summary.status.value,
                    deleted_at=summary.deleted_at,
                )
                .returning(cfsum.c.id, cfsum.c.created_at, cfsum.c.updated_at)
            )
            row = await self._one(insert_stmt)

        summary.id = row["id"]
        summary.created_at = row["created_at"]
        summary.updated_at = row["updated_at"]

    # Financial Snapshots

    async def list_snapshots_by_client(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ClientFinancialSnapshot]:
        stmt = (
            active_subscription_select(cfs, organization_id, subscription_id)
            .where(cfs.c.client_id == client_id)
            .order_by(cfs.c.as_of_date.desc(), cfs.c.version_number.desc())
            .limit(limit)
            .offset(offset)
        )
        return [self._row_to_snapshot(row) for row in await self._all(stmt)]

    async def get_snapshot_by_id(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
        snapshot_id: UUID,
        *,
        for_update: bool = False,
    ) -> ClientFinancialSnapshot | None:
        stmt = active_subscription_select(cfs, organization_id, subscription_id).where(
            cfs.c.client_id == client_id,
            cfs.c.id == snapshot_id,
        )
        if for_update:
            stmt = stmt.with_for_update()
        row = await self._first(stmt)
        return self._row_to_snapshot(row) if row is not None else None

    async def get_latest_snapshot(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
    ) -> ClientFinancialSnapshot | None:
        stmt = (
            active_subscription_select(cfs, organization_id, subscription_id)
            .where(cfs.c.client_id == client_id)
            .order_by(cfs.c.as_of_date.desc(), cfs.c.version_number.desc())
            .limit(1)
        )
        row = await self._first(stmt)
        return self._row_to_snapshot(row) if row is not None else None

    async def get_active_draft(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
        *,
        for_update: bool = False,
    ) -> ClientFinancialSnapshot | None:
        stmt = active_subscription_select(cfs, organization_id, subscription_id).where(
            cfs.c.client_id == client_id,
            cfs.c.status == FinancialSnapshotStatus.DRAFT.value,
        )
        if for_update:
            stmt = stmt.with_for_update()
        row = await self._first(stmt)
        return self._row_to_snapshot(row) if row is not None else None

    async def get_next_version_number(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
    ) -> int:
        # Intentionally includes soft-deleted rows because UNIQUE (..., version_number)
        # applies across all versions for the client.
        stmt = select(func.coalesce(func.max(cfs.c.version_number), 0) + 1).where(
            cfs.c.organization_id == organization_id,
            cfs.c.subscription_id == subscription_id,
            cfs.c.client_id == client_id,
        )
        return int(await self._scalar_one(stmt))

    async def add_snapshot(self, snapshot: ClientFinancialSnapshot) -> None:
        stmt = (
            insert(cfs)
            .values(
                id=snapshot.id,
                organization_id=snapshot.organization_id,
                subscription_id=snapshot.subscription_id,
                client_id=snapshot.client_id,
                version_number=snapshot.version_number,
                as_of_date=snapshot.as_of_date,
                label=snapshot.label,
                annual_income=snapshot.annual_income,
                risk_tolerance=(
                    snapshot.risk_tolerance.value
                    if snapshot.risk_tolerance is not None
                    else None
                ),
                target_retirement_age=snapshot.target_retirement_age,
                created_by_membership_id=snapshot.created_by_membership_id,
                created_by_agent_id=snapshot.created_by_agent_id,
                status=snapshot.status.value,
                finalized_at=snapshot.finalized_at,
                deleted_at=snapshot.deleted_at,
            )
            .returning(cfs.c.created_at, cfs.c.updated_at)
        )
        try:
            row = await self._one(stmt)
        except DBAPIError as exc:
            if _is_unique_violation(exc, "uq_client_financial_snapshots_one_draft"):
                raise DraftSnapshotAlreadyExistsError(
                    "Client already has an active draft financial snapshot."
                ) from exc
            raise
        snapshot.created_at = row["created_at"]
        snapshot.updated_at = row["updated_at"]

    async def save_snapshot(self, snapshot: ClientFinancialSnapshot) -> None:
        stmt = (
            update(cfs)
            .where(
                subscription_pk_where(
                    cfs, snapshot.organization_id, snapshot.subscription_id, snapshot.id
                ),
                cfs.c.client_id == snapshot.client_id,
            )
            .values(
                as_of_date=snapshot.as_of_date,
                label=snapshot.label,
                annual_income=snapshot.annual_income,
                risk_tolerance=(
                    snapshot.risk_tolerance.value
                    if snapshot.risk_tolerance is not None
                    else None
                ),
                target_retirement_age=snapshot.target_retirement_age,
                status=snapshot.status.value,
                finalized_at=snapshot.finalized_at,
                deleted_at=snapshot.deleted_at,
            )
            .returning(cfs.c.updated_at)
        )
        row = await self._first(stmt)
        if row is not None:
            snapshot.updated_at = row["updated_at"]

    # Line Items

    async def get_snapshot_items(
        self,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
        snapshot_id: UUID,
    ) -> tuple[
        list[ClientExpense],
        list[ClientIncome],
        list[ClientAsset],
        list[ClientDebt],
    ]:
        def _active_items(table):
            return (
                active_subscription_select(table, organization_id, subscription_id)
                .where(
                    table.c.client_id == client_id,
                    table.c.snapshot_id == snapshot_id,
                )
                .order_by(table.c.created_at.asc(), table.c.id.asc())
            )

        expenses = [self._row_to_expense(r) for r in await self._all(_active_items(ce))]
        incomes = [self._row_to_income(r) for r in await self._all(_active_items(ci))]
        assets = [self._row_to_asset(r) for r in await self._all(_active_items(ca))]
        debts = [self._row_to_debt(r) for r in await self._all(_active_items(cd))]
        return expenses, incomes, assets, debts

    async def replace_draft_items(
        self,
        *,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
        snapshot_id: UUID,
        expenses: list[ClientExpense],
        incomes: list[ClientIncome],
        assets: list[ClientAsset],
        debts: list[ClientDebt],
        now: datetime,
    ) -> None:
        await self.soft_delete_snapshot_items(
            organization_id=organization_id,
            subscription_id=subscription_id,
            client_id=client_id,
            snapshot_id=snapshot_id,
            now=now,
        )

        if expenses:
            rows = await self._all(
                insert(ce)
                .values(
                    [
                        {
                            "id": item.id,
                            "organization_id": organization_id,
                            "subscription_id": subscription_id,
                            "client_id": client_id,
                            "snapshot_id": snapshot_id,
                            "description": item.description,
                            "amount": item.amount,
                            "frequency": item.frequency.value,
                            "status": RecordStatus.ACTIVE.value,
                        }
                        for item in expenses
                    ]
                )
                .returning(ce.c.id, ce.c.created_at, ce.c.updated_at)
            )
            self._apply_timestamps(expenses, rows)

        if incomes:
            rows = await self._all(
                insert(ci)
                .values(
                    [
                        {
                            "id": item.id,
                            "organization_id": organization_id,
                            "subscription_id": subscription_id,
                            "client_id": client_id,
                            "snapshot_id": snapshot_id,
                            "description": item.description,
                            "amount": item.amount,
                            "frequency": item.frequency.value,
                            "status": RecordStatus.ACTIVE.value,
                        }
                        for item in incomes
                    ]
                )
                .returning(ci.c.id, ci.c.created_at, ci.c.updated_at)
            )
            self._apply_timestamps(incomes, rows)

        if assets:
            rows = await self._all(
                insert(ca)
                .values(
                    [
                        {
                            "id": item.id,
                            "organization_id": organization_id,
                            "subscription_id": subscription_id,
                            "client_id": client_id,
                            "snapshot_id": snapshot_id,
                            "description": item.description,
                            "value": item.value,
                            "status": RecordStatus.ACTIVE.value,
                        }
                        for item in assets
                    ]
                )
                .returning(ca.c.id, ca.c.created_at, ca.c.updated_at)
            )
            self._apply_timestamps(assets, rows)

        if debts:
            rows = await self._all(
                insert(cd)
                .values(
                    [
                        {
                            "id": item.id,
                            "organization_id": organization_id,
                            "subscription_id": subscription_id,
                            "client_id": client_id,
                            "snapshot_id": snapshot_id,
                            "description": item.description,
                            "balance": item.balance,
                            "interest_rate": item.interest_rate,
                            "status": RecordStatus.ACTIVE.value,
                        }
                        for item in debts
                    ]
                )
                .returning(cd.c.id, cd.c.created_at, cd.c.updated_at)
            )
            self._apply_timestamps(debts, rows)

    async def soft_delete_snapshot_items(
        self,
        *,
        organization_id: UUID,
        subscription_id: UUID,
        client_id: UUID,
        snapshot_id: UUID,
        now: datetime,
    ) -> None:
        for table in (ce, ci, ca, cd):
            await self._session.execute(
                update(table)
                .where(
                    table.c.organization_id == organization_id,
                    table.c.subscription_id == subscription_id,
                    table.c.client_id == client_id,
                    table.c.snapshot_id == snapshot_id,
                    table.c.deleted_at.is_(None),
                )
                .values(status=RecordStatus.DELETED.value, deleted_at=now)
            )

    @staticmethod
    def _apply_timestamps(items: list, rows) -> None:
        by_id = {row["id"]: row for row in rows}
        for item in items:
            row = by_id[item.id]
            item.created_at = row["created_at"]
            item.updated_at = row["updated_at"]

    @staticmethod
    def _row_to_summary(row: RowMapping) -> ClientFinancialSummary:
        return ClientFinancialSummary(
            id=row["id"],
            organization_id=row["organization_id"],
            subscription_id=row["subscription_id"],
            client_id=row["client_id"],
            annual_income=(
                Decimal(row["annual_income"])
                if row["annual_income"] is not None
                else None
            ),
            risk_tolerance=enum_or_none(RiskTolerance, row["risk_tolerance"]),
            target_retirement_age=row["target_retirement_age"],
            status=RecordStatus(str(row["status"])),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            deleted_at=row["deleted_at"],
        )

    @staticmethod
    def _row_to_snapshot(row: RowMapping) -> ClientFinancialSnapshot:
        return ClientFinancialSnapshot(
            id=row["id"],
            organization_id=row["organization_id"],
            subscription_id=row["subscription_id"],
            client_id=row["client_id"],
            version_number=int(row["version_number"]),
            as_of_date=row["as_of_date"],
            label=row["label"],
            annual_income=(
                Decimal(row["annual_income"])
                if row["annual_income"] is not None
                else None
            ),
            risk_tolerance=enum_or_none(RiskTolerance, row["risk_tolerance"]),
            target_retirement_age=row["target_retirement_age"],
            created_by_membership_id=row["created_by_membership_id"],
            created_by_agent_id=row["created_by_agent_id"],
            status=FinancialSnapshotStatus(str(row["status"])),
            finalized_at=row["finalized_at"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            deleted_at=row["deleted_at"],
        )

    @staticmethod
    def _row_to_expense(row: RowMapping) -> ClientExpense:
        return ClientExpense(
            id=row["id"],
            organization_id=row["organization_id"],
            subscription_id=row["subscription_id"],
            client_id=row["client_id"],
            snapshot_id=row["snapshot_id"],
            description=str(row["description"]),
            amount=Decimal(row["amount"]),
            frequency=CashFlowFrequency(str(row["frequency"])),
            status=RecordStatus(str(row["status"])),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            deleted_at=row["deleted_at"],
        )

    @staticmethod
    def _row_to_income(row: RowMapping) -> ClientIncome:
        return ClientIncome(
            id=row["id"],
            organization_id=row["organization_id"],
            subscription_id=row["subscription_id"],
            client_id=row["client_id"],
            snapshot_id=row["snapshot_id"],
            description=str(row["description"]),
            amount=Decimal(row["amount"]),
            frequency=CashFlowFrequency(str(row["frequency"])),
            status=RecordStatus(str(row["status"])),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            deleted_at=row["deleted_at"],
        )

    @staticmethod
    def _row_to_asset(row: RowMapping) -> ClientAsset:
        return ClientAsset(
            id=row["id"],
            organization_id=row["organization_id"],
            subscription_id=row["subscription_id"],
            client_id=row["client_id"],
            snapshot_id=row["snapshot_id"],
            description=str(row["description"]),
            value=Decimal(row["value"]),
            status=RecordStatus(str(row["status"])),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            deleted_at=row["deleted_at"],
        )

    @staticmethod
    def _row_to_debt(row: RowMapping) -> ClientDebt:
        return ClientDebt(
            id=row["id"],
            organization_id=row["organization_id"],
            subscription_id=row["subscription_id"],
            client_id=row["client_id"],
            snapshot_id=row["snapshot_id"],
            description=str(row["description"]),
            balance=Decimal(row["balance"]),
            interest_rate=Decimal(row["interest_rate"]),
            status=RecordStatus(str(row["status"])),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            deleted_at=row["deleted_at"],
        )
