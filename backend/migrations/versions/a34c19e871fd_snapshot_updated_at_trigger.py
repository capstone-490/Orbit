"""Update snapshot timestamps on modification.

Revision ID: a34c19e871fd
Revises: f91d3a8b7c42
"""

from collections.abc import Sequence

from alembic import op

revision: str = "a34c19e871fd"
down_revision: str | Sequence[str] | None = "f91d3a8b7c42"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF to_regclass('public.client_financial_snapshots') IS NULL THEN
                RAISE NOTICE 'Skipping snapshot timestamp trigger: table does not exist';
                RETURN;
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM pg_trigger
                WHERE tgrelid = 'public.client_financial_snapshots'::regclass
                  AND tgname = 'trg_client_financial_snapshots_updated_at'
                  AND NOT tgisinternal
            ) THEN
                CREATE TRIGGER trg_client_financial_snapshots_updated_at
                BEFORE UPDATE ON public.client_financial_snapshots
                FOR EACH ROW EXECUTE FUNCTION public.trigger_set_updated_at();
            END IF;
        END;
        $$;
    """)


def downgrade() -> None:
    raise NotImplementedError("Snapshot timestamp maintenance must not be removed.")
