"""The quotas of the flows on the assets they share on an account, the PnL of an execution on its quota, and the funding
of a payment divided in one row for each share; nothing changes for the accounts without a shared asset.
R1.1.10, ADR quote-dei-flussi-su-un-asset-condiviso.

Revision ID: 0075
Revises: 0074
"""

import sqlalchemy as sa
from alembic import op

revision = "0075"
down_revision = "0074"
branch_labels = None
depends_on = None

APPLICATION_ROLE = "autotrading_app"
TENANT_OF_TRANSACTION = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"
WHOLE_PAYMENT = sa.text("'00000000-0000-0000-0000-000000000000'")
FUNDING_KEY = ["tenant_id", "account_id", "asset", "paid_at"]


def upgrade() -> None:
    op.create_table(
        "flow_asset_quotas",
        sa.Column("flow_id", sa.Uuid, primary_key=True),
        sa.Column("asset", sa.Text, primary_key=True),
        sa.Column("tenant_id", sa.Uuid, sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("account_id", sa.Uuid, nullable=False),
        sa.Column("size", sa.Numeric, nullable=False),
        sa.Column("entry_price", sa.Numeric, nullable=False),
        sa.Column("leverage", sa.Integer, nullable=False),
        sa.Column("last_price", sa.Numeric, nullable=False),
        sa.ForeignKeyConstraint(["flow_id", "tenant_id"], ["flows.id", "flows.tenant_id"]),
    )
    op.create_index("flow_asset_quotas_of_account", "flow_asset_quotas", ["account_id"])
    op.execute("ALTER TABLE flow_asset_quotas ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE flow_asset_quotas FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY flow_asset_quotas_of_tenant ON flow_asset_quotas "
        f"USING (tenant_id = {TENANT_OF_TRANSACTION}) WITH CHECK (tenant_id = {TENANT_OF_TRANSACTION})"
    )
    op.execute(f"GRANT SELECT, INSERT, DELETE ON flow_asset_quotas TO {APPLICATION_ROLE}")
    op.add_column("account_fills", sa.Column("quota_pnl", sa.Numeric))
    op.add_column("account_funding", sa.Column("share_flow_id", sa.Uuid, nullable=False, server_default=WHOLE_PAYMENT))
    op.drop_constraint("account_funding_once", "account_funding")
    op.create_unique_constraint("account_funding_once", "account_funding", [*FUNDING_KEY, "share_flow_id"])


def downgrade() -> None:
    op.drop_constraint("account_funding_once", "account_funding")
    op.create_unique_constraint("account_funding_once", "account_funding", FUNDING_KEY)
    op.drop_column("account_funding", "share_flow_id")
    op.drop_column("account_fills", "quota_pnl")
    op.drop_table("flow_asset_quotas")
