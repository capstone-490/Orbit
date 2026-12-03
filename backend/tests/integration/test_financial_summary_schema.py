import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from scripts.synthetic.generator import generate
from scripts.synthetic.writer import (
    configure_transaction_context,
    insert_synthetic_rows,
)


async def test_tenant_financial_summary_accepts_lowercase_risk_tolerance(
    session_factory,
):
    data = generate(7854, organizations=1, advisors_per_org=1, clients_per_advisor=1)
    client = data["clients"][0]
    params = {
        "client_id": client["id"],
        "organization_id": client["organization_id"],
        "subscription_id": client["subscription_id"],
    }

    async with session_factory() as session:
        await session.begin()
        try:
            await configure_transaction_context(session)
            await insert_synthetic_rows(session, data)
            await session.execute(
                text("""
                    INSERT INTO client_financial_summaries
                        (client_id, organization_id, subscription_id)
                    VALUES (:client_id, :organization_id, :subscription_id)
                """),
                params,
            )
            update = text("""
                UPDATE client_financial_summaries SET risk_tolerance = :risk
                WHERE client_id = :client_id
            """)
            for value in ("conservative", "moderate", "aggressive", None):
                await session.execute(update, {**params, "risk": value})
                actual = await session.scalar(
                    text("""
                        SELECT risk_tolerance FROM client_financial_summaries
                        WHERE client_id = :client_id
                    """),
                    params,
                )
                assert actual == value

            for value in ("Moderate", "invalid"):
                with pytest.raises(IntegrityError):
                    async with session.begin_nested():
                        await session.execute(update, {**params, "risk": value})
        finally:
            await session.rollback()
