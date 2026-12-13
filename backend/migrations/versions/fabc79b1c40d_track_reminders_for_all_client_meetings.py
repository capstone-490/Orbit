# Above 50% AI-generated
"""track reminders for all client meetings

Revision ID: fabc79b1c40d
Revises: a261ea90689c
Create Date: 2026-12-12 23:42:50.935375

"""

from collections.abc import Sequence

from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "fabc79b1c40d"
down_revision: str | Sequence[str] | None = "a261ea90689c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        "fk_booking_reminders_booking",
        "booking_reminders",
        type_="foreignkey",
    )
    op.rename_table("booking_reminders", "meeting_reminders")
    op.alter_column(
        "meeting_reminders",
        "booking_id",
        new_column_name="meeting_id",
        existing_type=postgresql.UUID(as_uuid=True),
        existing_nullable=False,
    )
    op.execute(
        "ALTER TABLE meeting_reminders "
        "RENAME CONSTRAINT pk_booking_reminders TO pk_meeting_reminders"
    )
    op.execute(
        "ALTER TABLE meeting_reminders "
        "RENAME CONSTRAINT ck_booking_reminders_status TO ck_meeting_reminders_status"
    )
    op.execute("""
        UPDATE meeting_reminders AS reminder
        SET meeting_id = booking.internal_meeting_id
        FROM bookings AS booking
        WHERE reminder.organization_id = booking.organization_id
          AND reminder.subscription_id = booking.subscription_id
          AND reminder.meeting_id = booking.id
          AND booking.internal_meeting_id IS NOT NULL
    """)
    op.execute("""
        DELETE FROM meeting_reminders AS reminder
        WHERE NOT EXISTS (
            SELECT 1
            FROM meetings AS meeting
            WHERE meeting.id = reminder.meeting_id
              AND meeting.organization_id = reminder.organization_id
              AND meeting.subscription_id = reminder.subscription_id
        )
    """)
    op.create_foreign_key(
        "fk_meeting_reminders_meeting",
        "meeting_reminders",
        "meetings",
        ["meeting_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_meeting_reminders_meeting",
        "meeting_reminders",
        type_="foreignkey",
    )
    op.execute("""
        UPDATE meeting_reminders AS reminder
        SET meeting_id = booking.id
        FROM bookings AS booking
        WHERE booking.organization_id = reminder.organization_id
          AND booking.subscription_id = reminder.subscription_id
          AND booking.internal_meeting_id = reminder.meeting_id
    """)
    op.execute("""
        DELETE FROM meeting_reminders AS reminder
        WHERE NOT EXISTS (
            SELECT 1
            FROM bookings AS booking
            WHERE booking.organization_id = reminder.organization_id
              AND booking.subscription_id = reminder.subscription_id
              AND booking.id = reminder.meeting_id
        )
    """)
    op.execute(
        "ALTER TABLE meeting_reminders "
        "RENAME CONSTRAINT pk_meeting_reminders TO pk_booking_reminders"
    )
    op.execute(
        "ALTER TABLE meeting_reminders "
        "RENAME CONSTRAINT ck_meeting_reminders_status TO ck_booking_reminders_status"
    )
    op.alter_column(
        "meeting_reminders",
        "meeting_id",
        new_column_name="booking_id",
        existing_type=postgresql.UUID(as_uuid=True),
        existing_nullable=False,
    )
    op.rename_table("meeting_reminders", "booking_reminders")
    op.create_foreign_key(
        "fk_booking_reminders_booking",
        "booking_reminders",
        "bookings",
        ["organization_id", "subscription_id", "booking_id"],
        ["organization_id", "subscription_id", "id"],
        ondelete="CASCADE",
    )
