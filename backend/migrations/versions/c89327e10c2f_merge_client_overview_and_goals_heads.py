"""Merge client overview and financial goals migration heads.

Revision ID: c89327e10c2f
Revises: 391b52cfc003, f42c94d8570a
"""

from collections.abc import Sequence

revision: str = "c89327e10c2f"
down_revision: str | Sequence[str] | None = ("391b52cfc003", "f42c94d8570a")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Merge migration histories."""


def downgrade() -> None:
    """Restore the separate migration heads."""
