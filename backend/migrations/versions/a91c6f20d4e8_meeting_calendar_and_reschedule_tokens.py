"""Compatibility revision for meeting fields consolidated into the base schema.

Revision ID: a91c6f20d4e8
Revises: 8f5e19effc93
"""

from collections.abc import Sequence

revision: str = "a91c6f20d4e8"
down_revision: str | Sequence[str] | None = "8f5e19effc93"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Meeting columns are created by the consolidated schema migration."""


def downgrade() -> None:
    """No changes are made by this compatibility revision."""
