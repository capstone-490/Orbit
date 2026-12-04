# 50% or more AI-generated code

"""Merge presentation and protection-needs migration heads.

Revision ID: 4d91a6b27c03
Revises: 71e8c35a9d42, f427b7fbc5af
"""

from collections.abc import Sequence

revision: str = "4d91a6b27c03"
down_revision: str | Sequence[str] | None = ("71e8c35a9d42", "f427b7fbc5af")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Merge migration histories."""


def downgrade() -> None:
    """Restore the separate migration heads."""
