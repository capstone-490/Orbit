"""merge financial goals and meeting calendar heads

Revision ID: ec806172d998
Revises: 901dc549fcb1, a91c6f20d4e8
Create Date: 2026-11-30 05:45:11.044997

"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "ec806172d998"
down_revision: str | Sequence[str] | None = ("901dc549fcb1", "a91c6f20d4e8")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""


def downgrade() -> None:
    """Downgrade schema."""
