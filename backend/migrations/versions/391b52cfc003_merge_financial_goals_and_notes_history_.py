"""merge financial goals and notes history heads

Revision ID: 391b52cfc003
Revises: e7b0a9f442e9, ec806172d998
Create Date: 2026-12-01 04:10:45.678112

"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "391b52cfc003"
down_revision: str | Sequence[str] | None = ("e7b0a9f442e9", "ec806172d998")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""


def downgrade() -> None:
    """Downgrade schema."""
