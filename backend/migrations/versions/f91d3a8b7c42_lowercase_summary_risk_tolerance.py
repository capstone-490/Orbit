"""Use lowercase risk tolerance values in tenant financial summaries.

Revision ID: f91d3a8b7c42
Revises: e6a49c128b31
"""

from collections.abc import Sequence

from alembic import op

revision: str = "f91d3a8b7c42"
down_revision: str | Sequence[str] | None = "e6a49c128b31"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF to_regclass('public.client_financial_summaries') IS NULL THEN
                RAISE NOTICE 'Skipping risk tolerance: tenant summary table does not exist';
                RETURN;
            END IF;

            ALTER TABLE public.client_financial_summaries
                DROP CONSTRAINT client_financial_summaries_risk_tolerance_check;
            UPDATE public.client_financial_summaries
                SET risk_tolerance = lower(risk_tolerance)
                WHERE risk_tolerance IS NOT NULL
                  AND risk_tolerance <> lower(risk_tolerance);
            ALTER TABLE public.client_financial_summaries
                ADD CONSTRAINT client_financial_summaries_risk_tolerance_check
                CHECK (risk_tolerance IS NULL OR risk_tolerance IN (
                    'conservative', 'moderate', 'aggressive'
                ));
        END;
        $$;
    """)


def downgrade() -> None:
    raise NotImplementedError("Risk tolerance casing must not be reverted.")
