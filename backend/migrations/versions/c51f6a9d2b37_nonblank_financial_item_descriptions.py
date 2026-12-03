"""Reject blank descriptions in tenant financial items.

Revision ID: c51f6a9d2b37
Revises: b72e9c41d803
"""

from collections.abc import Sequence

from alembic import op

revision: str = "c51f6a9d2b37"
down_revision: str | Sequence[str] | None = "b72e9c41d803"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(r"""
        DO $$
        DECLARE
            t TEXT;
            constraint_name TEXT;
        BEGIN
            FOREACH t IN ARRAY ARRAY[
                'client_expenses', 'client_income', 'client_incomes', 'client_assets', 'client_debts'
            ]
            LOOP
                IF to_regclass(format('public.%I', t)) IS NULL THEN
                    RAISE NOTICE 'Skipping nonblank descriptions: public.% does not exist', t;
                    CONTINUE;
                END IF;
                constraint_name := 'ck_' || t || '_description_nonblank';
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint
                    WHERE conrelid = to_regclass(format('public.%I', t))
                      AND conname = constraint_name
                ) THEN
                    EXECUTE format($sql$
                        ALTER TABLE public.%I ADD CONSTRAINT %I
                        CHECK (length(btrim(description,
                            U&'\0009\000A\000B\000C\000D\001C\001D\001E\001F\0020\0085\00A0\1680'
                            || U&'\2000\2001\2002\2003\2004\2005\2006\2007\2008\2009\200A'
                            || U&'\2028\2029\202F\205F\3000')) > 0)
                    $sql$, t, constraint_name);
                END IF;
            END LOOP;
        END;
        $$;
    """)


def downgrade() -> None:
    raise NotImplementedError("Nonblank financial descriptions must not be removed.")
