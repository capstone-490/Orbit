"""
Populate database with demo data for Orbit using raw SQL.
Run from backend: python populate_db.py
"""

import sys

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

# Add backend to path
sys.path.insert(0, "/app")

from app.core.config import settings


def populate_database():
    """Populate database with demo organizations, subscriptions, and clients."""

    # Create engine with psycopg2 driver (synchronous)
    db_uri = settings.sqlalchemy_database_uri.replace(
        "postgresql+psycopg", "postgresql"
    )
    engine = create_engine(db_uri, echo=False)

    with engine.begin() as conn:
        try:
            # Try to disable RLS - but don't fail if it doesn't work
            # Create a separate connection for this since it may fail
            try:
                with engine.connect() as disable_conn:
                    disable_conn.execute(
                        text("ALTER TABLE organizations DISABLE ROW LEVEL SECURITY")
                    )
                    disable_conn.commit()
            except SQLAlchemyError:
                print("Warning: could not disable row-level security")

            # Create organization owner identity
            result = conn.execute(
                text("""
                INSERT INTO identities (issuer, subject, email, is_platform_operator)
                VALUES ('demo', 'org-owner', 'demo-owner@example.com', FALSE)
                ON CONFLICT (issuer, subject) DO UPDATE 
                SET email = EXCLUDED.email
                RETURNING id
            """)
            )
            owner_id = result.scalar()

            # Create organization
            result = conn.execute(
                text("""
                INSERT INTO organizations (name, owner_identity_id, status)
                VALUES ('Demo Organization', :owner_id, 'active')
                RETURNING id
            """),
                {"owner_id": str(owner_id)},
            )
            org_id = result.scalar()
            print(f"✅ Created organization: {org_id}")

            # Create subscription
            result = conn.execute(
                text("""
                INSERT INTO subscriptions (organization_id, name, status)
                VALUES (:org_id, 'Demo Subscription', 'active')
                RETURNING id
            """),
                {"org_id": str(org_id)},
            )
            sub_id = result.scalar()
            print(f"✅ Created subscription: {sub_id}")

            # Create advisor identity
            result = conn.execute(
                text("""
                INSERT INTO identities (issuer, subject, email)
                VALUES ('demo', 'demo-advisor', 'advisor@demo.example.com')
                ON CONFLICT (issuer, subject) DO UPDATE
                SET email = EXCLUDED.email
                RETURNING id
            """)
            )
            advisor_id = result.scalar()

            # Create advisor membership
            result = conn.execute(
                text("""
                INSERT INTO memberships (organization_id, identity_id, status)
                VALUES (:org_id, :advisor_id, 'active')
                RETURNING id
            """),
                {"org_id": str(org_id), "advisor_id": str(advisor_id)},
            )
            mem_id = result.scalar()
            print(f"✅ Created advisor membership: {mem_id}")

            # Create demo clients
            clients_data = [
                (
                    "Taylor Chen (Demo)",
                    "taylor.chen.demo@example.com",
                    "202-555-0104",
                    "400 Example Lane, Demo City, ON",
                    "1995-06-15",
                    "Healthcare administrator",
                    "insurance_education",
                ),
                (
                    "Alex Morgan (Demo)",
                    "alex.morgan.demo@example.com",
                    "202-555-0101",
                    "100 Example Avenue, Demo City, ON",
                    "1982-03-20",
                    "Teacher",
                    "financial_needs_analysis",
                ),
                (
                    "Jordan Lee (Demo)",
                    "jordan.lee.demo@example.com",
                    "202-555-0102",
                    "200 Sample Street, Demo City, ON",
                    "1988-11-10",
                    "Software designer",
                    "investment_education",
                ),
                (
                    "Sam Rivera (Demo)",
                    "sam.rivera.demo@example.com",
                    "202-555-0103",
                    "300 Fiction Road, Demo City, ON",
                    "1973-08-25",
                    "Small business owner",
                    "financial_plan",
                ),
            ]

            client_ids = {}
            for name, email, phone, address, dob, occupation, stage in clients_data:
                result = conn.execute(
                    text("""
                    INSERT INTO clients (organization_id, subscription_id, display_name, email, phone, address, date_of_birth, occupation, onboarding_stage, status)
                    VALUES (:org_id, :sub_id, :name, :email, :phone, :address, :dob::date, :occupation, :stage, 'active')
                    RETURNING id
                """),
                    {
                        "org_id": str(org_id),
                        "sub_id": str(sub_id),
                        "name": name,
                        "email": email,
                        "phone": phone,
                        "address": address,
                        "dob": dob,
                        "occupation": occupation,
                        "stage": stage,
                    },
                )
                client_id = result.scalar()
                client_ids[name] = client_id
                print(f"✅ Created client: {name}")

            # Add financial data for Taylor Chen
            taylor_id = client_ids["Taylor Chen (Demo)"]

            # Income
            conn.execute(
                text("""
                INSERT INTO client_income (organization_id, subscription_id, client_id, description, amount, frequency)
                VALUES (:org_id, :sub_id, :client_id, 'Uniqlo', 1500.00, 'weekly')
            """),
                {
                    "org_id": str(org_id),
                    "sub_id": str(sub_id),
                    "client_id": str(taylor_id),
                },
            )
            print("✅ Added income for Taylor Chen")

            # Expenses
            conn.execute(
                text("""
                INSERT INTO client_expenses (organization_id, subscription_id, client_id, description, amount, frequency)
                VALUES 
                    (:org_id, :sub_id, :client_id, 'Apartment', 700.00, 'monthly'),
                    (:org_id, :sub_id, :client_id, 'Grocery', 150.00, 'weekly')
            """),
                {
                    "org_id": str(org_id),
                    "sub_id": str(sub_id),
                    "client_id": str(taylor_id),
                },
            )
            print("✅ Added expenses for Taylor Chen")

            # Assets
            conn.execute(
                text("""
                INSERT INTO client_assets (organization_id, subscription_id, client_id, description, value)
                VALUES (:org_id, :sub_id, :client_id, 'House', 500000.00)
            """),
                {
                    "org_id": str(org_id),
                    "sub_id": str(sub_id),
                    "client_id": str(taylor_id),
                },
            )
            print("✅ Added assets for Taylor Chen")

            # Debts
            conn.execute(
                text("""
                INSERT INTO client_debts (organization_id, subscription_id, client_id, description, balance, interest_rate)
                VALUES (:org_id, :sub_id, :client_id, 'Coffee', 7.00, 10.0)
            """),
                {
                    "org_id": str(org_id),
                    "sub_id": str(sub_id),
                    "client_id": str(taylor_id),
                },
            )
            print("✅ Added debts for Taylor Chen")

            print("\n✅ Database population complete!")
            print("   - 1 organization")
            print("   - 1 subscription")
            print("   - 4 demo clients")
            print(
                "   - Financial data for Taylor Chen (income, expenses, assets, debts)"
            )

        except Exception as e:
            print(f"❌ Error: {e}")
            import traceback

            traceback.print_exc()
            raise


if __name__ == "__main__":
    populate_database()


if __name__ == "__main__":
    populate_database()


if __name__ == "__main__":
    populate_database()


if __name__ == "__main__":
    populate_database()


if __name__ == "__main__":
    populate_database()
