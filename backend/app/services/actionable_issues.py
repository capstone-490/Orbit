# 50% or more Ai-generated  code
from __future__ import annotations

from decimal import Decimal
from typing import Any

EMERGENCY_FUND_MONTHS = 3
HIGH_INTEREST_DEBT_THRESHOLD = Decimal(10)


def calculate_actionable_issues(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    """Derives actionable financial health flags from a normalized snapshot dict."""
    issues: list[dict[str, Any]] = []
    expenses = snapshot["expenses"]
    income = snapshot["income"]
    assets = snapshot["assets"]
    debts = snapshot["debts"]
    totals = snapshot["totals"]

    monthly_expenses = Decimal(totals["expenses"]["monthly_total"])
    emergency_assets = [
        asset
        for asset in assets
        if asset["description"].strip().lower() == "emergency fund"
    ]
    if expenses and emergency_assets and monthly_expenses > 0:
        emergency_savings = sum(
            (Decimal(asset["value"]) for asset in emergency_assets),
            Decimal(0),
        )
        target = monthly_expenses * EMERGENCY_FUND_MONTHS
        months_covered = (emergency_savings / monthly_expenses).quantize(Decimal("0.1"))
        is_healthy = emergency_savings >= target
        issues.append(
            {
                "type": "emergency_fund",
                "title": (
                    "Emergency Fund on Target" if is_healthy else "Low Emergency Fund"
                ),
                "status": "healthy" if is_healthy else "needs_action",
                "current_amount": emergency_savings,
                "target_amount": target,
                "months_covered": months_covered,
                "target_months": EMERGENCY_FUND_MONTHS,
            }
        )

    for debt in debts:
        interest_rate = Decimal(debt["interest_rate"])
        if interest_rate >= HIGH_INTEREST_DEBT_THRESHOLD:
            issues.append(
                {
                    "type": "high_interest_debt",
                    "title": "High-Interest Debt",
                    "status": "high_priority",
                    "debt_id": debt["id"],
                    "description": debt["description"],
                    "balance": Decimal(debt["balance"]),
                    "interest_rate": interest_rate,
                }
            )

    if income and expenses:
        monthly_income = Decimal(totals["income"]["monthly_total"])
        monthly_cash_flow = Decimal(totals["revenue"]["monthly_total"])
        if monthly_cash_flow > 0:
            title = "Positive Monthly Cash Flow"
            status = "healthy"
        elif monthly_cash_flow < 0:
            title = "Negative Monthly Cash Flow"
            status = "needs_action"
        else:
            title = "Balanced Monthly Cash Flow"
            status = "needs_action"
        issues.append(
            {
                "type": "cash_flow",
                "title": title,
                "status": status,
                "monthly_income": monthly_income,
                "monthly_expenses": monthly_expenses,
                "monthly_cash_flow": monthly_cash_flow,
            }
        )

    return issues
