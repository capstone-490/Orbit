"""Compatibility revision for protection needs consolidated into the base schema.

Revision ID: f427b7fbc5af
Revises: 8f5e19effc93
"""

from collections.abc import Sequence

revision: str = "f427b7fbc5af"
down_revision: str | Sequence[str] | None = "8f5e19effc93"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """The protection-needs table is created by the consolidated schema migration."""


def downgrade() -> None:
    """No changes are made by this compatibility revision."""
