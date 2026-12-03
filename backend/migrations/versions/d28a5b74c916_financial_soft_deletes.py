"""Use soft deletion for tenant financial records.

Revision ID: d28a5b74c916
Revises: c51f6a9d2b37
"""

from collections.abc import Sequence

from alembic import op

revision: str = "d28a5b74c916"
down_revision: str | Sequence[str] | None = "c51f6a9d2b37"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        DO $$
        DECLARE
            t TEXT;
            c RECORD;
        BEGIN
            FOREACH t IN ARRAY ARRAY[
                'client_financial_summaries', 'client_financial_snapshots',
                'client_expenses', 'client_income', 'client_incomes', 'client_assets', 'client_debts'
            ]
            LOOP
                IF to_regclass(format('public.%I', t)) IS NULL THEN
                    RAISE NOTICE 'Skipping financial soft delete: public.% does not exist', t;
                    CONTINUE;
                END IF;
                EXECUTE format(
                    'ALTER TABLE public.%I ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT ''active''',
                    t
                );
                EXECUTE format(
                    'ALTER TABLE public.%I ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ',
                    t
                );
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint
                    WHERE conrelid = to_regclass(format('public.%I', t))
                      AND conname = 'chk_' || t || '_soft_delete'
                ) THEN
                    EXECUTE format(
                        'ALTER TABLE public.%I ADD CONSTRAINT %I CHECK ((status = ''deleted'') = (deleted_at IS NOT NULL))',
                        t, 'chk_' || t || '_soft_delete'
                    );
                END IF;
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint
                    WHERE conrelid = to_regclass(format('public.%I', t))
                      AND conname = t || '_status_check'
                ) THEN
                    EXECUTE format(
                        'ALTER TABLE public.%I ADD CONSTRAINT %I CHECK (status IN (''active'', ''deleted''))',
                        t, t || '_status_check'
                    );
                END IF;
                FOR c IN
                    SELECT conname, pg_get_constraintdef(oid) AS definition
                    FROM pg_constraint
                    WHERE conrelid = to_regclass(format('public.%I', t))
                      AND contype = 'f' AND confdeltype = 'c'
                      AND confrelid IN (
                          to_regclass('public.clients'),
                          to_regclass('public.client_financial_snapshots')
                      )
                LOOP
                    EXECUTE format('ALTER TABLE public.%I DROP CONSTRAINT %I', t, c.conname);
                    EXECUTE format(
                        'ALTER TABLE public.%I ADD CONSTRAINT %I %s',
                        t, c.conname, replace(c.definition, ' ON DELETE CASCADE', '')
                    );
                END LOOP;
            END LOOP;
        END;
        $$;
    """)


def downgrade() -> None:
    raise NotImplementedError("Financial soft-deletion state must not be discarded.")
