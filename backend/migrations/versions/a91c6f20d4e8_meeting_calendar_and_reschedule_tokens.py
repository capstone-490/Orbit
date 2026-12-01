# Below 50% AI-generated
"""Store Google event IDs and hashed public reschedule tokens.

Revision ID: a91c6f20d4e8
Revises: 8f5e19effc93
Create Date: 2026-11-28
"""

from collections.abc import Sequence

from alembic import op

revision: str = "a91c6f20d4e8"
down_revision: str | Sequence[str] | None = "8f5e19effc93"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE t_meetings ADD COLUMN IF NOT EXISTS google_event_id TEXT")
    op.execute(
        "ALTER TABLE t_meetings ADD COLUMN IF NOT EXISTS reschedule_token_hash TEXT"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_t_meetings_reschedule_token_hash "
        "ON t_meetings (reschedule_token_hash)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_t_meetings_reschedule_token_hash")
    op.execute("ALTER TABLE t_meetings DROP COLUMN IF EXISTS reschedule_token_hash")
    op.execute("ALTER TABLE t_meetings DROP COLUMN IF EXISTS google_event_id")
