"""Enable tenant isolation for financial snapshot items.

Revision ID: d79e3b15c4a8
Revises: c89327e10c2f
"""

from collections.abc import Sequence

from alembic import op

revision: str = "d79e3b15c4a8"
down_revision: str | Sequence[str] | None = "c89327e10c2f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        DO $$
        DECLARE
            t TEXT;
        BEGIN
            FOREACH t IN ARRAY ARRAY['client_income', 'client_incomes', 'client_assets', 'client_debts']
            LOOP
                IF to_regclass(format('public.%I', t)) IS NULL THEN
                    RAISE NOTICE 'Skipping tenant policy: public.% does not exist', t;
                    CONTINUE;
                END IF;
                EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t);
                EXECUTE format('ALTER TABLE public.%I FORCE ROW LEVEL SECURITY', t);
                IF NOT EXISTS (
                    SELECT 1 FROM pg_policies
                    WHERE schemaname = 'public'
                      AND tablename = t
                      AND policyname = 'tenant_isolation_fence'
                ) THEN
                    EXECUTE format($policy$
                        CREATE POLICY tenant_isolation_fence ON public.%I
                        FOR ALL
                        USING (
                            (SELECT is_rls_bypassed())
                            OR organization_id = (SELECT current_tenant_org_id())
                        )
                        WITH CHECK (
                            (SELECT is_rls_bypassed())
                            OR organization_id = (SELECT current_tenant_org_id())
                        )
                    $policy$, t);
                END IF;
            END LOOP;
        END;
        $$;
    """)


def downgrade() -> None:
    raise NotImplementedError("Tenant isolation must not be removed by downgrade.")
