# 50% or more AI-generated code
import re
from datetime import date
from decimal import Decimal
from typing import Literal, Self

from fastapi import APIRouter, Depends, HTTPException
from psycopg import Cursor
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.auth import get_current_advisor
from app.dependencies.db import get_connection

router = APIRouter(
    prefix="/clients",
    tags=["Clients"],
    dependencies=[Depends(get_current_advisor)],
)


def calculate_age(birth_date: date | None, today: date | None = None) -> int | None:
    if birth_date is None:
        return None
    current_date = today or date.today()
    return (
        current_date.year
        - birth_date.year
        - ((current_date.month, current_date.day) < (birth_date.month, birth_date.day))
    )


def validate_birth_date(value: date | None) -> date | None:
    if value is not None:
        age = calculate_age(value)
        if value > date.today() or age is None or age > 130:
            raise ValueError(
                "Date of birth must be in the past and age must be 0 to 130."
            )
    return value


class ClientCreate(BaseModel):
    name: str = Field(min_length=1)
    email: EmailStr
    phone_number: str = Field(min_length=1)
    address: str | None = None
    date_of_birth: date | None = None
    occupation: str | None = None
    timeline: (
        Literal[
            "Corporate Introduction",
            "Investment Education",
            "Tax Education",
            "Insurance Education",
            "Financial Needs Analysis",
            "Financial Plan",
        ]
        | None
    ) = None
    annual_income: Decimal | None = Field(
        default=None, ge=0, max_digits=14, decimal_places=2
    )
    risk_tolerance: Literal["Conservative", "Moderate", "Aggressive"] | None = None
    target_retirement_age: int | None = Field(default=None, ge=0, le=130)

    _validate_birth_date = field_validator("date_of_birth")(validate_birth_date)

    @field_validator("phone_number")
    @classmethod
    def validate_phone_number(cls, value: str) -> str:
        phone = value.strip()
        if not re.fullmatch(r"\+?[\d\s().-]+", phone):
            raise ValueError("Please enter a valid Canadian or US phone number.")

        digits = re.sub(r"\D", "", phone)
        if len(digits) == 11 and digits.startswith("1"):
            digits = digits[1:]
        elif len(digits) != 10:
            raise ValueError("Please enter a valid 10-digit phone number.")

        if digits[0] not in "23456789" or digits[3] not in "23456789":
            raise ValueError("Please enter a valid Canadian or US phone number.")

        return phone


class ClientUpdate(BaseModel):
    name: str | None = None
    phone_number: str | None = None
    email: EmailStr | None = None
    address: str | None = None
    age: int | None = Field(default=None, ge=0, le=130)
    date_of_birth: date | None = None
    occupation: str | None = None
    timeline: (
        Literal[
            "Corporate Introduction",
            "Investment Education",
            "Tax Education",
            "Insurance Education",
            "Financial Needs Analysis",
            "Financial Plan",
        ]
        | None
    ) = None
    annual_income: Decimal | None = Field(
        default=None, ge=0, max_digits=14, decimal_places=2
    )
    risk_tolerance: Literal["Conservative", "Moderate", "Aggressive"] | None = None
    target_retirement_age: int | None = Field(default=None, ge=0, le=130)

    _validate_birth_date = field_validator("date_of_birth")(validate_birth_date)

    @model_validator(mode="after")
    def validate_age_input(self) -> Self:
        if {"age", "date_of_birth"} <= self.model_fields_set:
            raise ValueError("Provide either age or date_of_birth, not both.")
        return self


ExpenseFrequency = Literal["weekly", "monthly", "annually"]


class ClientExpenseInput(BaseModel):
    description: str = Field(min_length=1, max_length=120)
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    frequency: ExpenseFrequency

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        description = value.strip()
        if not description:
            raise ValueError("Expense description cannot be blank.")
        return description


IncomeFrequency = Literal["weekly", "monthly", "annually"]


class ClientIncomeInput(BaseModel):
    description: str = Field(min_length=1, max_length=120)
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    frequency: IncomeFrequency

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        description = value.strip()
        if not description:
            raise ValueError("Income description cannot be blank.")
        return description


class ClientAssetInput(BaseModel):
    description: str = Field(min_length=1, max_length=120)
    value: Decimal = Field(gt=0, max_digits=14, decimal_places=2)

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        description = value.strip()
        if not description:
            raise ValueError("Asset description cannot be blank.")
        return description


class ClientDebtInput(BaseModel):
    description: str = Field(min_length=1, max_length=120)
    balance: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    interest_rate: Decimal = Field(ge=0, max_digits=5, decimal_places=2)

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        description = value.strip()
        if not description:
            raise ValueError("Debt description cannot be blank.")
        return description


class ClientFinancialSnapshotInput(BaseModel):
    expenses: list[ClientExpenseInput] = Field(default_factory=list, max_length=100)
    income: list[ClientIncomeInput] = Field(default_factory=list, max_length=100)
    assets: list[ClientAssetInput] = Field(default_factory=list, max_length=100)
    debts: list[ClientDebtInput] = Field(default_factory=list, max_length=100)


CLIENT_SELECT = """
    SELECT c.id, c.name, c.email, c.phone_number,
           c.address, c.age, c.occupation,
           c.timeline, c.created_at, c.updated_at,
           s.annual_income, s.risk_tolerance, s.target_retirement_age
    FROM t_clients AS c
    LEFT JOIN t_client_financial_summaries AS s ON s.client_id = c.id
"""


def _snapshot_totals(
    expenses: list[dict], income: list[dict], assets: list[dict], debts: list[dict]
) -> dict[str, dict[str, Decimal] | Decimal]:
    def annual_total(items: list[dict]) -> Decimal:
        multipliers = {"weekly": 52, "monthly": 12, "annually": 1}
        return sum(
            (
                Decimal(item["amount"]) * multipliers[item["frequency"]]
                for item in items
            ),
            Decimal(0),
        )

    def period_totals(annual: Decimal) -> dict[str, Decimal]:
        return {
            "weekly_total": (annual / 52).quantize(Decimal("0.01")),
            "monthly_total": (annual / 12).quantize(Decimal("0.01")),
            "annual_total": annual.quantize(Decimal("0.01")),
        }

    expense_annual = annual_total(expenses)
    income_annual = annual_total(income)
    total_assets = sum((Decimal(asset["value"]) for asset in assets), Decimal(0))
    total_debts = sum((Decimal(debt["balance"]) for debt in debts), Decimal(0))
    return {
        "expenses": period_totals(expense_annual),
        "income": period_totals(income_annual),
        "revenue": period_totals(income_annual - expense_annual),
        "assets": {"total": total_assets.quantize(Decimal("0.01"))},
        "debts": {"total": total_debts.quantize(Decimal("0.01"))},
        "net_worth": (total_assets - total_debts).quantize(Decimal("0.01")),
    }


@router.get("")
def list_clients(advisor: dict[str, int] = Depends(get_current_advisor)):
    with get_connection(str(advisor["id"]), "Advisor") as conn, conn.cursor() as cur:
        cur.execute(
            CLIENT_SELECT
            + """
            WHERE c.advisor_id = %(advisor_id)s
            ORDER BY c.created_at DESC, c.id DESC
            """,
            {"advisor_id": advisor["id"]},
        )

        columns = [column.name for column in cur.description]
        rows = cur.fetchall()

    return [dict(zip(columns, row)) for row in rows]


@router.get("/{client_id}")
def get_client(
    client_id: int,
    advisor: dict[str, int] = Depends(get_current_advisor),
):
    with get_connection(str(advisor["id"]), "Advisor") as conn, conn.cursor() as cur:
        cur.execute(
            CLIENT_SELECT
            + """
            WHERE c.id = %(client_id)s AND c.advisor_id = %(advisor_id)s
            """,
            {"client_id": client_id, "advisor_id": advisor["id"]},
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Client not found")

        columns = [column.name for column in cur.description]
        return dict(zip(columns, row))


# Create a new client
@router.post("", status_code=201)
def create_client(
    client: ClientCreate,
    advisor: dict[str, int] = Depends(get_current_advisor),
):
    data = client.model_dump()
    data["advisor_id"] = advisor["id"]
    data["age"] = calculate_age(client.date_of_birth)
    data.pop("date_of_birth", None)
    summary_fields = {
        "annual_income": data.pop("annual_income"),
        "risk_tolerance": data.pop("risk_tolerance"),
        "target_retirement_age": data.pop("target_retirement_age"),
    }

    for field in ("address", "age", "occupation", "timeline"):
        if data[field] == "":
            data[field] = None

    try:
        with (
            get_connection(str(advisor["id"]), "Advisor") as conn,
            conn.cursor() as cur,
        ):
            cur.execute(
                """
                INSERT INTO t_clients (
                    advisor_id, name, email, phone_number,
                    address, age, occupation, timeline
                )
                VALUES (
                    %(advisor_id)s, %(name)s, %(email)s, %(phone_number)s,
                    %(address)s, %(age)s, %(occupation)s, %(timeline)s
                )
                RETURNING id
                """,
                data,
            )
            client_id = cur.fetchone()[0]

            summary_values = {
                key: value for key, value in summary_fields.items() if value is not None
            }
            if summary_values:
                fields = ", ".join(summary_values)
                placeholders = ", ".join(f"%({field})s" for field in summary_values)
                cur.execute(
                    f"""
                    INSERT INTO t_client_financial_summaries (client_id, {fields})
                    VALUES (%(client_id)s, {placeholders})
                    """,
                    {"client_id": client_id, **summary_values},
                )

        return {
            "id": client_id,
            "message": "Client created successfully",
        }

    except UniqueViolation:
        raise HTTPException(
            status_code=409,
            detail="A client with this email or phone number already exists.",
        )


@router.patch("/{client_id}")
def update_client(
    client_id: int,
    client: ClientUpdate,
    advisor: dict[str, int] = Depends(get_current_advisor),
):
    try:
        return _update_client(client_id, client, advisor)
    except UniqueViolation:
        raise HTTPException(
            status_code=409,
            detail="A client with this email or phone number already exists.",
        )


def _update_client(
    client_id: int,
    client: ClientUpdate,
    advisor: dict[str, int],
):
    updates = client.model_dump(exclude_unset=True)
    if "date_of_birth" in updates:
        updates["age"] = calculate_age(updates.pop("date_of_birth"))
    client_fields = {
        "name",
        "phone_number",
        "email",
        "address",
        "age",
        "occupation",
        "timeline",
    }
    summary_fields = {
        "annual_income",
        "risk_tolerance",
        "target_retirement_age",
    }

    if not updates:
        raise HTTPException(
            status_code=400,
            detail="No valid fields provided for update",
        )

    with get_connection(str(advisor["id"]), "Advisor") as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT id
            FROM t_clients
            WHERE id = %(client_id)s AND advisor_id = %(advisor_id)s
            FOR UPDATE
            """,
            {"client_id": client_id, "advisor_id": advisor["id"]},
        )
        if cur.fetchone() is None:
            raise HTTPException(
                status_code=404,
                detail="Client not found",
            )

        client_updates = {
            key: value for key, value in updates.items() if key in client_fields
        }
        if client_updates:
            set_clause = ", ".join(f"{field} = %({field})s" for field in client_updates)
            cur.execute(
                f"""
                UPDATE t_clients
                SET {set_clause}, updated_at = NOW()
                WHERE id = %(client_id)s AND advisor_id = %(advisor_id)s
                """,
                {
                    **client_updates,
                    "client_id": client_id,
                    "advisor_id": advisor["id"],
                },
            )

        summary_updates = {
            key: value for key, value in updates.items() if key in summary_fields
        }
        if summary_updates:
            fields = ", ".join(summary_updates)
            placeholders = ", ".join(f"%({field})s" for field in summary_updates)
            set_clause = ", ".join(
                f"{field} = EXCLUDED.{field}" for field in summary_updates
            )
            cur.execute(
                f"""
                INSERT INTO t_client_financial_summaries (client_id, {fields})
                VALUES (%(client_id)s, {placeholders})
                ON CONFLICT (client_id) DO UPDATE
                SET {set_clause}, updated_at = NOW()
                """,
                {"client_id": client_id, **summary_updates},
            )

        cur.execute(
            CLIENT_SELECT
            + """
            WHERE c.id = %(client_id)s AND c.advisor_id = %(advisor_id)s
            """,
            {"client_id": client_id, "advisor_id": advisor["id"]},
        )
        updated_client = cur.fetchone()
        columns = [column.name for column in cur.description]
        result = dict(zip(columns, updated_client))

    result["message"] = "Client updated successfully"
    return result


def _read_financial_snapshot(cur: Cursor, client_id: int) -> dict:
    queries = {
        "expenses": """
            SELECT id, description, amount, frequency
            FROM t_client_expenses WHERE client_id = %(client_id)s ORDER BY id
        """,
        "income": """
            SELECT id, description, amount, frequency
            FROM t_client_income WHERE client_id = %(client_id)s ORDER BY id
        """,
        "assets": """
            SELECT id, description, value
            FROM t_client_assets WHERE client_id = %(client_id)s ORDER BY id
        """,
        "debts": """
            SELECT id, description, balance, interest_rate
            FROM t_client_debts WHERE client_id = %(client_id)s ORDER BY id
        """,
    }
    data: dict[str, list[dict]] = {}
    for name, query in queries.items():
        cur.execute(query, {"client_id": client_id})
        assert cur.description is not None
        columns = [column.name for column in cur.description]
        data[name] = [dict(zip(columns, row)) for row in cur.fetchall()]

    return {
        **data,
        "totals": _snapshot_totals(
            data["expenses"], data["income"], data["assets"], data["debts"]
        ),
    }


@router.get("/{client_id}/financial-snapshot")
def get_client_financial_snapshot(
    client_id: int,
    advisor: dict[str, int] = Depends(get_current_advisor),
):
    with get_connection(str(advisor["id"]), "Advisor") as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT id FROM t_clients
            WHERE id = %(client_id)s AND advisor_id = %(advisor_id)s
            """,
            {"client_id": client_id, "advisor_id": advisor["id"]},
        )
        if cur.fetchone() is None:
            raise HTTPException(status_code=404, detail="Client not found")

        return _read_financial_snapshot(cur, client_id)


@router.put("/{client_id}/financial-snapshot")
def replace_client_financial_snapshot(
    client_id: int,
    snapshot: ClientFinancialSnapshotInput,
    advisor: dict[str, int] = Depends(get_current_advisor),
):
    with get_connection(str(advisor["id"]), "Advisor") as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT id FROM t_clients
            WHERE id = %(client_id)s AND advisor_id = %(advisor_id)s
            FOR UPDATE
            """,
            {"client_id": client_id, "advisor_id": advisor["id"]},
        )
        if cur.fetchone() is None:
            raise HTTPException(status_code=404, detail="Client not found")

        cur.execute(
            """
            INSERT INTO t_client_financial_snapshots (client_id)
            VALUES (%(client_id)s)
            ON CONFLICT (client_id) DO UPDATE
            SET updated_at = NOW()
            """,
            {"client_id": client_id},
        )

        cur.execute(
            "DELETE FROM t_client_expenses WHERE client_id = %(client_id)s",
            {"client_id": client_id},
        )
        if snapshot.expenses:
            cur.executemany(
                """
                INSERT INTO t_client_expenses (
                    client_id, description, amount, frequency
                )
                VALUES (%(client_id)s, %(description)s, %(amount)s, %(frequency)s)
                """,
                [
                    {"client_id": client_id, **expense.model_dump()}
                    for expense in snapshot.expenses
                ],
            )

        cur.execute(
            "DELETE FROM t_client_income WHERE client_id = %(client_id)s",
            {"client_id": client_id},
        )
        if snapshot.income:
            cur.executemany(
                """
                INSERT INTO t_client_income (
                    client_id, description, amount, frequency
                )
                VALUES (%(client_id)s, %(description)s, %(amount)s, %(frequency)s)
                """,
                [
                    {"client_id": client_id, **inc.model_dump()}
                    for inc in snapshot.income
                ],
            )

        cur.execute(
            "DELETE FROM t_client_assets WHERE client_id = %(client_id)s",
            {"client_id": client_id},
        )
        if snapshot.assets:
            cur.executemany(
                """
                INSERT INTO t_client_assets (
                    client_id, description, value
                )
                VALUES (%(client_id)s, %(description)s, %(value)s)
                """,
                [
                    {"client_id": client_id, **asset.model_dump()}
                    for asset in snapshot.assets
                ],
            )

        cur.execute(
            "DELETE FROM t_client_debts WHERE client_id = %(client_id)s",
            {"client_id": client_id},
        )
        if snapshot.debts:
            cur.executemany(
                """
                INSERT INTO t_client_debts (
                    client_id, description, balance, interest_rate
                )
                VALUES (%(client_id)s, %(description)s, %(balance)s, %(interest_rate)s)
                """,
                [
                    {"client_id": client_id, **debt.model_dump()}
                    for debt in snapshot.debts
                ],
            )

        return _read_financial_snapshot(cur, client_id)
