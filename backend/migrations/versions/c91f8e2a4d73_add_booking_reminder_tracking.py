# Above 50% AI-generated
"""add booking reminder tracking

Revision ID: c91f8e2a4d73
Revises: 8f5e19effc93
Create Date: 2026-12-10 21:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "c91f8e2a4d73"
down_revision: str | Sequence[str] | None = "8f5e19effc93"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "idx_bookings_confirmed_start",
        "bookings",
        [sa.text("lower(slot_range)")],
        postgresql_where=sa.text("status = 'CONFIRMED'"),
    )
    op.create_table(
        "booking_reminders",
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("subscription_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("booking_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "status",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'claimed'"),
        ),
        sa.Column(
            "claimed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "status IN ('claimed', 'sent', 'failed')",
            name="ck_booking_reminders_status",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "subscription_id", "booking_id"],
            ["bookings.organization_id", "bookings.subscription_id", "bookings.id"],
            name="fk_booking_reminders_booking",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "booking_id", "scheduled_at", name="pk_booking_reminders"
        ),
    )
    op.execute("""
        ALTER TABLE booking_reminders ENABLE ROW LEVEL SECURITY;
        ALTER TABLE booking_reminders FORCE ROW LEVEL SECURITY;
        CREATE POLICY tenant_isolation_fence ON booking_reminders
        FOR ALL
        USING (
            (SELECT is_rls_bypassed())
            OR organization_id = (SELECT current_tenant_org_id())
        )
        WITH CHECK (
            (SELECT is_rls_bypassed())
            OR organization_id = (SELECT current_tenant_org_id())
        );
    """)


def downgrade() -> None:
    op.drop_table("booking_reminders")
    op.drop_index("idx_bookings_confirmed_start", table_name="bookings")
