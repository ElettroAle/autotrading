"""The funding of the positions of the simulated exchange, each payment of one tenant under row level security.

Every simulated position keeps the last hour whose funding it settled; a position already open when the migration runs
owes the funding of the hours after it. One row per payment, by account, asset and hour of the rate, with the amount
the account received (negative when it paid) and the instant it was settled at, which the ledger reads it from. R6.3.5,
ADR funding-orario-del-conto-simulato-dai-tassi-reali.

Revision ID: 0068
Revises: 0067
"""

import sqlalchemy as sa
from alembic import op

revision = "0068"
down_revision = "0067"
branch_labels = None
depends_on = None

APPLICATION_ROLE = "autotrading_app"
TENANT_OF_TRANSACTION = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.add_column(
        "simulated_positions",
        sa.Column("funded_until", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.alter_column("simulated_positions", "funded_until", server_default=None)
    op.create_table(
        "simulated_funding",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid, sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("account_id", sa.Uuid, sa.ForeignKey("simulated_accounts.account_id"), nullable=False),
        sa.Column("coin", sa.Text, nullable=False),
        sa.Column("amount", sa.Numeric, nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("account_id", "coin", "paid_at", name="simulated_funding_once"),
    )
    op.create_index("simulated_funding_of_account", "simulated_funding", ["tenant_id", "account_id", "recorded_at"])
    op.execute("ALTER TABLE simulated_funding ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE simulated_funding FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY simulated_funding_of_tenant ON simulated_funding "
        f"USING (tenant_id = {TENANT_OF_TRANSACTION}) WITH CHECK (tenant_id = {TENANT_OF_TRANSACTION})"
    )
    # The history is written once, never changed or deleted.
    op.execute(f"GRANT SELECT, INSERT ON simulated_funding TO {APPLICATION_ROLE}")


def downgrade() -> None:
    op.drop_table("simulated_funding")
    op.drop_column("simulated_positions", "funded_until")
