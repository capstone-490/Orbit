"""merge client feature migration heads

Revision ID: f42c94d8570a
Revises: ec806172d998, e41a3d8f6c20, e7b0a9f442e9
"""

from collections.abc import Sequence

revision: str = "f42c94d8570a"
down_revision: str | Sequence[str] | None = (
    "ec806172d998",
    "e41a3d8f6c20",
    "e7b0a9f442e9",
)
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""


def downgrade() -> None:
    """Downgrade schema."""
