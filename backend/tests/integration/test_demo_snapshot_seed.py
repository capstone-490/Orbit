from decimal import Decimal
from uuid import uuid4

from sqlalchemy import text

from scripts.seed_db import _seed_demo_snapshot


def test_demo_snapshot_is_seeded_once_and_preserves_edits(db_session):
    suffix = uuid4().hex
    advisor_id = db_session.execute(
        text("""
            INSERT INTO t_advisors (username, email, password_hash)
            VALUES (:username, :email, 'test-hash')
            RETURNING id
        """),
        {"username": f"seed-{suffix}", "email": f"seed-{suffix}@example.com"},
    ).scalar_one()
    client_id = db_session.execute(
        text("""
            INSERT INTO t_clients (advisor_id, name, email, phone_number)
            VALUES (:advisor_id, 'Demo snapshot', :email, :phone)
            RETURNING id
        """),
        {
            "advisor_id": advisor_id,
            "email": f"client-{suffix}@example.com",
            "phone": suffix,
        },
    ).scalar_one()

    _seed_demo_snapshot(db_session, client_id)

    income = db_session.execute(
        text("""
            SELECT description, amount, frequency FROM t_client_income
            WHERE client_id = :client_id
        """),
        {"client_id": client_id},
    ).all()
    expenses = db_session.execute(
        text("""
            SELECT description, amount, frequency FROM t_client_expenses
            WHERE client_id = :client_id ORDER BY description
        """),
        {"client_id": client_id},
    ).all()
    asset = db_session.execute(
        text("SELECT description, value FROM t_client_assets WHERE client_id = :id"),
        {"id": client_id},
    ).one()
    debt = db_session.execute(
        text("""
            SELECT description, balance, interest_rate FROM t_client_debts
            WHERE client_id = :id
        """),
        {"id": client_id},
    ).one()
    assert income == [("Uniqlo", Decimal("1500.00"), "weekly")]
    assert expenses == [
        ("Apartment", Decimal("700.00"), "monthly"),
        ("Grocery", Decimal("150.00"), "weekly"),
    ]
    assert asset == ("House", Decimal("500000.00"))
    assert debt == ("Coffee", Decimal("7.00"), Decimal("10.00"))

    db_session.execute(
        text("UPDATE t_client_income SET amount = 2000 WHERE client_id = :id"),
        {"id": client_id},
    )
    db_session.execute(
        text("DELETE FROM t_client_expenses WHERE client_id = :id"),
        {"id": client_id},
    )
    _seed_demo_snapshot(db_session, client_id)

    assert db_session.execute(
        text("SELECT amount FROM t_client_income WHERE client_id = :id"),
        {"id": client_id},
    ).scalar_one() == Decimal("2000.00")
    assert (
        db_session.execute(
            text("SELECT count(*) FROM t_client_expenses WHERE client_id = :id"),
            {"id": client_id},
        ).scalar_one()
        == 0
    )
