# 50% or more Ai-generated code
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, field_validator

from app.api.v2.schemas.base import RequestSchema, ResponseSchema
from app.domain.enums import CashFlowFrequency, FinancialSnapshotStatus, RiskTolerance


def _clean_description(value: str) -> str:
    clean = value.strip()
    if not clean:
        raise ValueError("Description cannot be blank.")
    return clean


# Financial Summary


class FinancialSummaryUpsertRequest(RequestSchema):
    annual_income: Decimal | None = Field(
        default=None, ge=0, max_digits=14, decimal_places=2
    )
    risk_tolerance: RiskTolerance | None = None
    target_retirement_age: int | None = Field(default=None, ge=0, le=130)


class FinancialSummaryResponse(ResponseSchema):
    id: UUID
    client_id: UUID
    annual_income: Decimal | None
    risk_tolerance: RiskTolerance | None
    target_retirement_age: int | None
    created_at: datetime | None
    updated_at: datetime | None


# Snapshot Line Items


class ExpenseInput(RequestSchema):
    description: str = Field(min_length=1, max_length=120)
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    frequency: CashFlowFrequency

    _validate_desc = field_validator("description")(_clean_description)


class IncomeInput(RequestSchema):
    description: str = Field(min_length=1, max_length=120)
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    frequency: CashFlowFrequency

    _validate_desc = field_validator("description")(_clean_description)


class AssetInput(RequestSchema):
    description: str = Field(min_length=1, max_length=120)
    value: Decimal = Field(gt=0, max_digits=14, decimal_places=2)

    _validate_desc = field_validator("description")(_clean_description)


class DebtInput(RequestSchema):
    description: str = Field(min_length=1, max_length=120)
    balance: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    interest_rate: Decimal = Field(ge=0, max_digits=5, decimal_places=2)

    _validate_desc = field_validator("description")(_clean_description)


class ExpenseResponse(ResponseSchema):
    id: UUID
    description: str
    amount: Decimal
    frequency: CashFlowFrequency


class IncomeResponse(ResponseSchema):
    id: UUID
    description: str
    amount: Decimal
    frequency: CashFlowFrequency


class AssetResponse(ResponseSchema):
    id: UUID
    description: str
    value: Decimal


class DebtResponse(ResponseSchema):
    id: UUID
    description: str
    balance: Decimal
    interest_rate: Decimal


# Financial Snapshots


class FinancialSnapshotCreateRequest(RequestSchema):
    as_of_date: date | None = None
    label: str | None = Field(default=None, max_length=120)
    annual_income: Decimal | None = Field(
        default=None, ge=0, max_digits=14, decimal_places=2
    )
    risk_tolerance: RiskTolerance | None = None
    target_retirement_age: int | None = Field(default=None, ge=0, le=130)
    clone_from_latest: bool = False
    expenses: list[ExpenseInput] | None = Field(default=None, max_length=100)
    incomes: list[IncomeInput] | None = Field(default=None, max_length=100)
    assets: list[AssetInput] | None = Field(default=None, max_length=100)
    debts: list[DebtInput] | None = Field(default=None, max_length=100)


class FinancialSnapshotReplaceRequest(RequestSchema):
    as_of_date: date | None = None
    label: str | None = Field(default=None, max_length=120)
    annual_income: Decimal | None = Field(
        default=None, ge=0, max_digits=14, decimal_places=2
    )
    risk_tolerance: RiskTolerance | None = None
    target_retirement_age: int | None = Field(default=None, ge=0, le=130)
    expenses: list[ExpenseInput] = Field(default_factory=list, max_length=100)
    incomes: list[IncomeInput] = Field(default_factory=list, max_length=100)
    assets: list[AssetInput] = Field(default_factory=list, max_length=100)
    debts: list[DebtInput] = Field(default_factory=list, max_length=100)


class PeriodTotalsResponse(ResponseSchema):
    weekly_total: Decimal
    monthly_total: Decimal
    annual_total: Decimal


class FinancialSnapshotTotalsResponse(ResponseSchema):
    expenses: PeriodTotalsResponse
    income: PeriodTotalsResponse
    revenue: PeriodTotalsResponse
    assets_total: Decimal
    debts_total: Decimal
    net_worth: Decimal


class FinancialSnapshotMetadataResponse(ResponseSchema):
    id: UUID
    client_id: UUID
    version_number: int
    as_of_date: date
    label: str | None
    annual_income: Decimal | None
    risk_tolerance: RiskTolerance | None
    target_retirement_age: int | None
    status: FinancialSnapshotStatus
    finalized_at: datetime | None
    created_at: datetime | None
    updated_at: datetime | None


class FinancialSnapshotDetailResponse(ResponseSchema):
    snapshot: FinancialSnapshotMetadataResponse
    expenses: list[ExpenseResponse]
    incomes: list[IncomeResponse]
    assets: list[AssetResponse]
    debts: list[DebtResponse]
    totals: FinancialSnapshotTotalsResponse


# Actionable Issues


class EmergencyFundIssueResponse(ResponseSchema):
    type: Literal["emergency_fund"]
    title: str
    status: Literal["healthy", "needs_action"]
    current_amount: Decimal
    target_amount: Decimal
    months_covered: Decimal
    target_months: int


class HighInterestDebtIssueResponse(ResponseSchema):
    type: Literal["high_interest_debt"]
    title: str
    status: Literal["high_priority"]
    debt_id: UUID
    description: str
    balance: Decimal
    interest_rate: Decimal


class CashFlowIssueResponse(ResponseSchema):
    type: Literal["cash_flow"]
    title: str
    status: Literal["healthy", "needs_action"]
    monthly_income: Decimal
    monthly_expenses: Decimal
    monthly_cash_flow: Decimal


ActionableIssueResponse = Annotated[
    EmergencyFundIssueResponse | HighInterestDebtIssueResponse | CashFlowIssueResponse,
    Field(discriminator="type"),
]
