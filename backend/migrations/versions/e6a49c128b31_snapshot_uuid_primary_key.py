"""Use a separate UUID primary key for client financial snapshots.

Revision ID: e6a49c128b31
Revises: d79e3b15c4a8
"""

from collections.abc import Sequence

from alembic import op

revision: str = "e6a49c128b31"
down_revision: str | Sequence[str] | None = "d79e3b15c4a8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        DO $$
        DECLARE
            primary_key_name TEXT;
            primary_key_columns TEXT[];
        BEGIN
            IF to_regclass('public.client_financial_snapshots') IS NULL THEN
                RAISE NOTICE 'Skipping snapshot primary key: table does not exist';
                RETURN;
            END IF;

            ALTER TABLE public.client_financial_snapshots
                ADD COLUMN IF NOT EXISTS id UUID DEFAULT uuidv7();
            UPDATE public.client_financial_snapshots SET id = uuidv7() WHERE id IS NULL;
            ALTER TABLE public.client_financial_snapshots
                ALTER COLUMN id SET DEFAULT uuidv7(),
                ALTER COLUMN id SET NOT NULL,
                ALTER COLUMN client_id SET NOT NULL;

            SELECT c.conname, array_agg(a.attname::text ORDER BY k.ordinality)
            INTO primary_key_name, primary_key_columns
            FROM pg_constraint c
            CROSS JOIN LATERAL unnest(c.conkey) WITH ORDINALITY AS k(attnum, ordinality)
            JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = k.attnum
            WHERE c.conrelid = 'public.client_financial_snapshots'::regclass
              AND c.contype = 'p'
            GROUP BY c.conname;

            IF primary_key_columns = ARRAY['client_id']::text[] THEN
                EXECUTE format(
                    'ALTER TABLE public.client_financial_snapshots DROP CONSTRAINT %I',
                    primary_key_name
                );
                ALTER TABLE public.client_financial_snapshots ADD PRIMARY KEY (id);
            ELSIF primary_key_columns IS DISTINCT FROM ARRAY['id']::text[] THEN
                RAISE EXCEPTION 'Unexpected client_financial_snapshots primary key: %',
                    primary_key_columns;
            END IF;
        END;
        $$;
    """)


def downgrade() -> None:
    raise NotImplementedError("Snapshot IDs must not be removed by downgrade.")
