# Below 50% AI-generated
"""merge reminder and client presentation heads

Revision ID: a261ea90689c
Revises: 71e8c35a9d42, b87e5c4d2a19
Create Date: 2026-12-12 23:30:54.010997

"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "a261ea90689c"
down_revision: str | Sequence[str] | None = ("71e8c35a9d42", "b87e5c4d2a19")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Merge independent reminder and presentation schema branches."""


def downgrade() -> None:
    """Split the migration graph back into its independent branches."""
