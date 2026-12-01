"""merge task and meeting migrations

Revision ID: 43b48ed0ca29
Revises: a91c6f20d4e8, c720e46a9d11
Create Date: 2026-11-29 18:20:41.499033

"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "43b48ed0ca29"
down_revision: str | Sequence[str] | None = ("a91c6f20d4e8", "c720e46a9d11")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Merge the task and meeting migration branches."""


def downgrade() -> None:
    """No schema changes are made by this merge revision."""
