from decimal import Decimal
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.api.v1.routers import actionable_issues, clients
from app.auth import create_access_token
from app.main import app


def make_snapshot(expenses=None, income=None, assets=None, debts=None):
    expenses = expenses or []
    income = income or []
    assets = assets or []
    debts = debts or []

    return {
        "expenses": expenses,
        "income": income,
        "assets": assets,
        "debts": debts,
        "totals": clients._snapshot_totals(expenses, income, assets, debts),
    }


def test_no_financial_data():
    snapshot = make_snapshot()

    assert actionable_issues.calculate_actionable_issues(snapshot) == []


@pytest.mark.parametrize(
    ("savings", "expected_status"),
    [
        ("9000", "needs_action"),
        ("18000", "healthy"),
        ("30000", "healthy"),
    ],
)
def test_emergency_fund(savings, expected_status):
    snapshot = make_snapshot(
        expenses=[{"amount": Decimal(6000), "frequency": "monthly"}],
        assets=[{"description": "Emergency Fund", "value": Decimal(savings)}],
    )

    issues = actionable_issues.calculate_actionable_issues(snapshot)

    assert len(issues) == 1
    assert issues[0]["type"] == "emergency_fund"
    assert issues[0]["status"] == expected_status
    assert issues[0]["current_amount"] == Decimal(savings)
    assert issues[0]["target_amount"] == Decimal(18000)


def test_emergency_fund_description():
    snapshot = make_snapshot(
        expenses=[{"amount": Decimal(6000), "frequency": "monthly"}],
        assets=[
            {"description": " emergency FUND ", "value": Decimal(9000)},
            {"description": "Emergency Fund", "value": Decimal(1000)},
            {"description": "House", "value": Decimal(400000)},
        ],
    )

    issues = actionable_issues.calculate_actionable_issues(snapshot)

    assert len(issues) == 1
    assert issues[0]["current_amount"] == Decimal(10000)


def test_no_identifiable_emergency_fund():
    snapshot = make_snapshot(
        expenses=[{"amount": Decimal(6000), "frequency": "monthly"}],
        assets=[{"description": "House", "value": Decimal(400000)}],
    )

    assert actionable_issues.calculate_actionable_issues(snapshot) == []


def test_emergency_fund_without_expenses():
    snapshot = make_snapshot(
        assets=[{"description": "Emergency Fund", "value": Decimal(9000)}],
    )

    assert actionable_issues.calculate_actionable_issues(snapshot) == []


@pytest.mark.parametrize(
    ("interest_rate", "expected_count"),
    [
        ("19.99", 1),
        ("10.00", 1),
        ("9.99", 0),
        ("5.00", 0),
    ],
)
def test_high_interest_debt(interest_rate, expected_count):
    snapshot = make_snapshot(
        debts=[
            {
                "id": 1,
                "description": "Credit card",
                "balance": Decimal(10000),
                "interest_rate": Decimal(interest_rate),
            }
        ],
    )

    issues = actionable_issues.calculate_actionable_issues(snapshot)

    assert len(issues) == expected_count

    if expected_count:
        assert issues[0]["type"] == "high_interest_debt"
        assert issues[0]["status"] == "high_priority"
        assert issues[0]["balance"] == Decimal(10000)
        assert issues[0]["interest_rate"] == Decimal(interest_rate)


@pytest.mark.parametrize(
    ("income", "expected_cash_flow", "expected_status"),
    [
        ("10000", "4000", "healthy"),
        ("4000", "-2000", "needs_action"),
        ("6000", "0", "needs_action"),
    ],
)
def test_monthly_cash_flow(income, expected_cash_flow, expected_status):
    snapshot = make_snapshot(
        income=[{"amount": Decimal(income), "frequency": "monthly"}],
        expenses=[{"amount": Decimal(6000), "frequency": "monthly"}],
    )

    issues = actionable_issues.calculate_actionable_issues(snapshot)

    assert len(issues) == 1
    assert issues[0]["type"] == "cash_flow"
    assert issues[0]["status"] == expected_status
    assert issues[0]["monthly_cash_flow"] == Decimal(expected_cash_flow)


@pytest.mark.parametrize(
    ("income", "expenses"),
    [
        ([{"amount": Decimal(5000), "frequency": "monthly"}], []),
        ([], [{"amount": Decimal(3000), "frequency": "monthly"}]),
    ],
)
def test_cash_flow_missing_data(income, expenses):
    snapshot = make_snapshot(income=income, expenses=expenses)

    assert actionable_issues.calculate_actionable_issues(snapshot) == []


def test_cash_flow_different_frequencies():
    snapshot = make_snapshot(
        income=[{"amount": Decimal(120000), "frequency": "annually"}],
        expenses=[{"amount": Decimal(1200), "frequency": "weekly"}],
    )

    issues = actionable_issues.calculate_actionable_issues(snapshot)

    assert len(issues) == 1
    assert issues[0]["monthly_income"] == Decimal(10000)
    assert issues[0]["monthly_expenses"] == Decimal(5200)
    assert issues[0]["monthly_cash_flow"] == Decimal(4800)
    assert issues[0]["status"] == "healthy"


def test_all_rules():
    snapshot = make_snapshot(
        income=[{"amount": Decimal(10300), "frequency": "monthly"}],
        expenses=[{"amount": Decimal(6000), "frequency": "monthly"}],
        assets=[{"description": "Emergency Fund", "value": Decimal(9000)}],
        debts=[
            {
                "id": 1,
                "description": "Credit card",
                "balance": Decimal(10000),
                "interest_rate": Decimal("19.99"),
            }
        ],
    )

    issues = actionable_issues.calculate_actionable_issues(snapshot)

    assert len(issues) == 3
    assert issues[0]["type"] == "emergency_fund"
    assert issues[1]["type"] == "high_interest_debt"
    assert issues[2]["type"] == "cash_flow"


def test_get_actionable_issues(monkeypatch):
    snapshot = make_snapshot(
        income=[{"amount": Decimal(10000), "frequency": "monthly"}],
        expenses=[{"amount": Decimal(6000), "frequency": "monthly"}],
    )

    mock_snapshot = MagicMock(return_value=snapshot)

    monkeypatch.setattr(
        actionable_issues,
        "get_client_financial_snapshot",
        mock_snapshot,
    )

    client = TestClient(
        app,
        headers={"Authorization": f"Bearer {create_access_token(1)}"},
    )

    response = client.get("/api/v1/clients/1/actionable-issues")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["type"] == "cash_flow"
    assert response.json()[0]["status"] == "healthy"

    mock_snapshot.assert_called_once()


def test_other_advisor_cannot_access_actionable_issues(monkeypatch):
    mock_connection = MagicMock()
    mock_cursor = MagicMock()

    mock_connection.__enter__.return_value = mock_connection
    mock_connection.cursor.return_value.__enter__.return_value = mock_cursor
    mock_cursor.fetchone.return_value = None

    monkeypatch.setattr(
        clients,
        "get_connection",
        MagicMock(return_value=mock_connection),
    )

    client = TestClient(
        app,
        headers={"Authorization": f"Bearer {create_access_token(2)}"},
    )

    response = client.get("/api/v1/clients/1/actionable-issues")

    assert response.status_code == 404
    assert response.json()["detail"] == "Client not found"

    mock_cursor.execute.assert_called_once()

    query, params = mock_cursor.execute.call_args.args

    assert "advisor_id" in query
    assert params == {"client_id": 1, "advisor_id": 2}


def test_unauthenticated_request():
    client = TestClient(app)

    response = client.get("/api/v1/clients/1/actionable-issues")

    assert response.status_code == 401
