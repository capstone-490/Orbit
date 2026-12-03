"""add protection needs

Revision ID: f427b7fbc5af
Revises: e83a76c2d541
Create Date: 2026-12-02 01:29:33.043023

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f427b7fbc5af"
down_revision: str | Sequence[str] | None = "e83a76c2d541"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "t_protection_needs",
        sa.Column(
            "id",
            sa.BigInteger(),
            sa.Identity(),
            primary_key=True,
        ),
        sa.Column("client_id", sa.BigInteger(), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("secured", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["client_id"],
            ["t_clients.id"],
            name="fk_t_protection_needs_client",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "amount >= 0",
            name="t_protection_needs_amount_check",
        ),
    )

    op.create_index(
        "idx_t_protection_needs_client_id",
        "t_protection_needs",
        ["client_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "idx_t_protection_needs_client_id",
        table_name="t_protection_needs",
    )
    op.drop_table("t_protection_needs")
