"""Compatibility marker for schema changes consolidated into 396579aa7849.

Revision ID: 328a31aa5f1e
Revises: 396579aa7849
"""

from collections.abc import Sequence

# Alembic revision compatibility for databases already stamped at this merge.
revision: str = "328a31aa5f1e"
down_revision: str | Sequence[str] | None = "396579aa7849"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Schema changes from the former branches are included in 396579aa7849."""


def downgrade() -> None:
    """The compatibility marker has no independent schema changes."""
