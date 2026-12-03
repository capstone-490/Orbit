# Substantial AI assistance used.
# AI was used to assist with database schema design, Alembic migration
# development, foreign key constraints, and database permissions.
# The migration was reviewed, adapted, and validated locally by me.

"""add client note history

Revision ID: 3dd67c53b52a
Revises: 8f5e19effc93
Create Date: 2026-11-28 17:43:03.911117

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "3dd67c53b52a"
down_revision: str | Sequence[str] | None = "8f5e19effc93"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "t_note_history",
        sa.Column(
            "id",
            sa.BigInteger(),
            sa.Identity(),
            primary_key=True,
        ),
        sa.Column(
            "note_id",
            sa.BigInteger(),
            nullable=False,
        ),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "version_number",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "edited_by",
            sa.BigInteger(),
            nullable=False,
        ),
        sa.Column(
            "version_updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "archived_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["note_id"],
            ["t_notes.id"],
            name="fk_t_note_history_note",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "note_id",
            "version_number",
            name="uq_t_note_history_version",
        ),
        sa.CheckConstraint(
            "version_number >= 1",
            name="ck_t_note_history_version",
        ),
    )

    # These roles correspond to the application runtime
    # and automated test environments.
    # Restrict their permissions to preserve append-only
    # note history.

    # Preserve historical versions by restricting application roles.
    for role in ("orbit_app", "orbit_test"):
        op.execute(f"""
            GRANT SELECT, INSERT
            ON TABLE public.t_note_history
            TO {role};
        """)

        op.execute(f"""
            REVOKE UPDATE, DELETE, TRUNCATE
            ON TABLE public.t_note_history
            FROM {role};
        """)


def downgrade() -> None:
    op.drop_table("t_note_history")
