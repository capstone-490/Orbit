# 50% or more AI-generated
# AI was used to assist with API endpoint development, SQL queries,
# validation, and error handling. The business logic was designed and
# implemented by me with AI assistance. All AI-generated code was
# manually reviewed, adapted, and tested to ensure correctness.
from fastapi import APIRouter, Depends

from app.api.v1.routers.clients import get_client_financial_snapshot
from app.auth import get_current_advisor
from app.services.actionable_issues import (
    EMERGENCY_FUND_MONTHS,
    HIGH_INTEREST_DEBT_THRESHOLD,
    calculate_actionable_issues,
)

__all__ = [
    "EMERGENCY_FUND_MONTHS",
    "HIGH_INTEREST_DEBT_THRESHOLD",
    "calculate_actionable_issues",
    "get_actionable_issues",
    "router",
]

router = APIRouter(
    tags=["Actionable Issues"],
    dependencies=[Depends(get_current_advisor)],
)


@router.get("/clients/{client_id}/actionable-issues")
def get_actionable_issues(
    client_id: int,
    advisor: dict[str, int] = Depends(get_current_advisor),
):
    snapshot = get_client_financial_snapshot(client_id, advisor)
    return calculate_actionable_issues(snapshot)
