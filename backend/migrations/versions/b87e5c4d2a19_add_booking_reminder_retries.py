# Above 50% AI-generated
"""add retry metadata to booking reminders

Revision ID: b87e5c4d2a19
Revises: c91f8e2a4d73
Create Date: 2026-12-13 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b87e5c4d2a19"
down_revision: str | Sequence[str] | None = "c91f8e2a4d73"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "booking_reminders",
        sa.Column(
            "attempts",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
    )
    op.add_column(
        "booking_reminders",
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "booking_reminders",
        sa.Column("last_error", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("booking_reminders", "last_error")
    op.drop_column("booking_reminders", "next_retry_at")
    op.drop_column("booking_reminders", "attempts")
