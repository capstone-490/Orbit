"""add task category and priority

Revision ID: c720e46a9d11
Revises: 8f5e19effc93
Create Date: 2026-11-24

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c720e46a9d11"
down_revision: str | Sequence[str] | None = "8f5e19effc93"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE t_tasks
            ADD COLUMN category TEXT NOT NULL DEFAULT 'Presentations'
                CHECK (category IN ('Presentations', 'Follow-ups')),
            ADD COLUMN priority TEXT NOT NULL DEFAULT 'Medium'
                CHECK (priority IN ('Low', 'Medium', 'High'))
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE t_tasks
            DROP COLUMN priority,
            DROP COLUMN category
        """
    )
