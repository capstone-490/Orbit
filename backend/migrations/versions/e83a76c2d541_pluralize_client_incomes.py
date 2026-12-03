"""Rename the tenant income table to match other line-item tables.

Revision ID: e83a76c2d541
Revises: d28a5b74c916
"""

from collections.abc import Sequence

from alembic import op

revision: str = "e83a76c2d541"
down_revision: str | Sequence[str] | None = "d28a5b74c916"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        DO $$
        DECLARE
            item RECORD;
        BEGIN
            IF to_regclass('public.client_income') IS NULL THEN
                IF to_regclass('public.client_incomes') IS NULL THEN
                    RAISE NOTICE 'Skipping income table rename: table does not exist';
                END IF;
                RETURN;
            END IF;
            IF to_regclass('public.client_incomes') IS NOT NULL THEN
                RAISE EXCEPTION 'Cannot rename client_income: client_incomes already exists';
            END IF;
            ALTER TABLE public.client_income RENAME TO client_incomes;

            FOR item IN
                SELECT conname FROM pg_constraint
                WHERE conrelid = 'public.client_incomes'::regclass
                  AND strpos(conname, 'client_income') > 0
                  AND strpos(conname, 'client_incomes') = 0
            LOOP
                EXECUTE format(
                    'ALTER TABLE public.client_incomes RENAME CONSTRAINT %I TO %I',
                    item.conname, replace(item.conname, 'client_income', 'client_incomes')
                );
            END LOOP;
            FOR item IN
                SELECT indexname FROM pg_indexes
                WHERE schemaname = 'public' AND tablename = 'client_incomes'
                  AND strpos(indexname, 'client_income') > 0
                  AND strpos(indexname, 'client_incomes') = 0
            LOOP
                EXECUTE format(
                    'ALTER INDEX public.%I RENAME TO %I',
                    item.indexname, replace(item.indexname, 'client_income', 'client_incomes')
                );
            END LOOP;
        END;
        $$;
    """)


def downgrade() -> None:
    raise NotImplementedError("The tenant income table name must not be reverted.")
