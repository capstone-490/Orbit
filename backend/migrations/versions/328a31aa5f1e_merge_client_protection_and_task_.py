"""merge client protection and task migrations

Revision ID: 328a31aa5f1e
Revises: 43b48ed0ca29, f427b7fbc5af
Create Date: 2026-12-07 17:37:45.111991

"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "328a31aa5f1e"
down_revision: str | Sequence[str] | None = ("43b48ed0ca29", "f427b7fbc5af")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Merge the protection-needs and task migration branches."""


def downgrade() -> None:
    """No schema changes are made by this merge revision."""
