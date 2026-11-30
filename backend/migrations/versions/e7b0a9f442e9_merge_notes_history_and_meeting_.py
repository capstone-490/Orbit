# AI assistance used.
# AI was used to assist with identifying conflicting Alembic migration
# heads and resolving the migration dependency conflict.
# The merge migration was generated using Alembic and validated locally.

"""merge notes history and meeting calendar migrations

Revision ID: e7b0a9f442e9
Revises: 3dd67c53b52a, a91c6f20d4e8
Create Date: 2026-11-29 23:33:32.863083

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e7b0a9f442e9'
down_revision: Union[str, Sequence[str], None] = ('3dd67c53b52a', 'a91c6f20d4e8')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
