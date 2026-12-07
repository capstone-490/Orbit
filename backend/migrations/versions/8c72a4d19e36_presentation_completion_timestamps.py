# Less than 50% AI-generated code

"""Store presentation completion timestamps.

Revision ID: 8c72a4d19e36
Revises: 4d91a6b27c03
"""

from collections.abc import Sequence

from alembic import op

revision: str = "8c72a4d19e36"
down_revision: str | Sequence[str] | None = "4d91a6b27c03"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE t_client_presentation_status
        ALTER COLUMN completed_at TYPE TIMESTAMPTZ
        USING completed_at::timestamp AT TIME ZONE 'UTC'
    """)


def downgrade() -> None:
    op.execute("""
        ALTER TABLE t_client_presentation_status
        ALTER COLUMN completed_at TYPE DATE
        USING (completed_at AT TIME ZONE 'UTC')::date
    """)
