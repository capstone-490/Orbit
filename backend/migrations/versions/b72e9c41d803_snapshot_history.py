"""Allow multiple financial snapshots per client.

Revision ID: b72e9c41d803
Revises: a34c19e871fd
"""

from collections.abc import Sequence

from alembic import op

revision: str = "b72e9c41d803"
down_revision: str | Sequence[str] | None = "a34c19e871fd"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        DO $$
        DECLARE
            t TEXT;
            constraint_name TEXT;
            previous_bypass TEXT;
        BEGIN
            IF to_regclass('public.client_financial_snapshots') IS NULL THEN
                RAISE NOTICE 'Skipping snapshot history: table does not exist';
                RETURN;
            END IF;

            previous_bypass := current_setting('app.bypass_rls', true);
            PERFORM set_config('app.bypass_rls', 'on', true);

            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conrelid = 'public.client_financial_snapshots'::regclass
                  AND conname = 'uq_snapshots_tenant_client_id'
            ) THEN
                ALTER TABLE public.client_financial_snapshots
                    ADD CONSTRAINT uq_snapshots_tenant_client_id
                    UNIQUE (organization_id, subscription_id, client_id, id);
            END IF;

            FOREACH t IN ARRAY ARRAY[
                'client_expenses', 'client_income', 'client_incomes', 'client_assets', 'client_debts'
            ]
            LOOP
                IF to_regclass(format('public.%I', t)) IS NULL THEN
                    RAISE NOTICE 'Skipping snapshot history: public.% does not exist', t;
                    CONTINUE;
                END IF;

                EXECUTE format('ALTER TABLE public.%I ADD COLUMN IF NOT EXISTS snapshot_id UUID', t);
                EXECUTE format($sql$
                    UPDATE public.%I AS item
                    SET snapshot_id = snapshot.id
                    FROM public.client_financial_snapshots AS snapshot
                    WHERE item.snapshot_id IS NULL
                      AND item.organization_id = snapshot.organization_id
                      AND item.subscription_id = snapshot.subscription_id
                      AND item.client_id = snapshot.client_id
                $sql$, t);
                EXECUTE format('ALTER TABLE public.%I ALTER COLUMN snapshot_id SET NOT NULL', t);

                FOR constraint_name IN
                    SELECT c.conname
                    FROM pg_constraint c
                    WHERE c.conrelid = to_regclass(format('public.%I', t))
                      AND c.confrelid = 'public.client_financial_snapshots'::regclass
                      AND c.contype = 'f'
                      AND (
                          SELECT array_agg(a.attname::text ORDER BY k.ordinality)
                          FROM unnest(c.conkey) WITH ORDINALITY AS k(attnum, ordinality)
                          JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = k.attnum
                      ) = ARRAY['organization_id', 'subscription_id', 'client_id']::text[]
                LOOP
                    EXECUTE format('ALTER TABLE public.%I DROP CONSTRAINT %I', t, constraint_name);
                END LOOP;

                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint
                    WHERE conrelid = to_regclass(format('public.%I', t))
                      AND conname = 'fk_' || t || '_snapshot'
                ) THEN
                    EXECUTE format($sql$
                        ALTER TABLE public.%I ADD CONSTRAINT %I
                        FOREIGN KEY (organization_id, subscription_id, client_id, snapshot_id)
                        REFERENCES public.client_financial_snapshots
                            (organization_id, subscription_id, client_id, id)
                        ON DELETE CASCADE
                    $sql$, t, 'fk_' || t || '_snapshot');
                END IF;
                EXECUTE format(
                    'CREATE INDEX IF NOT EXISTS %I ON public.%I (snapshot_id)',
                    'idx_' || t || '_snapshot_id', t
                );
            END LOOP;

            FOR constraint_name IN
                SELECT c.conname
                FROM pg_constraint c
                WHERE c.conrelid = 'public.client_financial_snapshots'::regclass
                  AND c.contype = 'u'
                  AND (
                      SELECT array_agg(a.attname::text ORDER BY k.ordinality)
                      FROM unnest(c.conkey) WITH ORDINALITY AS k(attnum, ordinality)
                      JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = k.attnum
                  ) = ARRAY['organization_id', 'subscription_id', 'client_id']::text[]
            LOOP
                EXECUTE format(
                    'ALTER TABLE public.client_financial_snapshots DROP CONSTRAINT %I',
                    constraint_name
                );
            END LOOP;
            PERFORM set_config('app.bypass_rls', COALESCE(previous_bypass, 'off'), true);
        END;
        $$;
    """)


def downgrade() -> None:
    raise NotImplementedError("Snapshot history must not be discarded by downgrade.")
