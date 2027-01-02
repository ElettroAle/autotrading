"""The model of a trial, the cost of the calls of its cycles, and the training cutoffs the user declares for models,
under row level security.
US 317 R4.2.1, US 328 R4.2.5, ADR prove-dei-flussi-discrezionali, ADR cutoff-dei-modelli-per-le-prove.

Revision ID: 0080
Revises: 0079
"""

import sqlalchemy as sa
from alembic import op

revision = "0080"
down_revision = "0079"
branch_labels = None
depends_on = None

APPLICATION_ROLE = "autotrading_app"
TENANT_OF_TRANSACTION = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.add_column("trials", sa.Column("model", sa.Text))
    op.add_column("trials", sa.Column("catalog_cutoff", sa.Date))
    op.add_column("trial_cycles", sa.Column("input_tokens", sa.Integer))
    op.add_column("trial_cycles", sa.Column("output_tokens", sa.Integer))
    op.add_column("trial_cycles", sa.Column("cost_usd", sa.Numeric))
    op.add_column(
        "trial_cycles", sa.Column("call_without_usage", sa.Boolean, nullable=False, server_default=sa.false())
    )
    op.create_table(
        "model_cutoffs",
        sa.Column("tenant_id", sa.Uuid, sa.ForeignKey("tenants.id"), primary_key=True),
        sa.Column("model", sa.Text, primary_key=True),
        sa.Column("cutoff", sa.Date, nullable=False),
    )
    op.execute("ALTER TABLE model_cutoffs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE model_cutoffs FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY model_cutoffs_of_tenant ON model_cutoffs "
        f"USING (tenant_id = {TENANT_OF_TRANSACTION}) WITH CHECK (tenant_id = {TENANT_OF_TRANSACTION})"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON model_cutoffs TO {APPLICATION_ROLE}")


def downgrade() -> None:
    op.drop_table("model_cutoffs")
    for column in ("call_without_usage", "cost_usd", "output_tokens", "input_tokens"):
        op.drop_column("trial_cycles", column)
    op.drop_column("trials", "catalog_cutoff")
    op.drop_column("trials", "model")
