"""The orders at limit waiting on the accounts of the simulated exchange, each of one tenant under row level security.

One row per order the simulated exchange accepted, under the identifier the platform gave it: what was asked, the
leverage and the rules of the market it was accepted with, the instant it was sent at and the instant up to which the
real trades were already looked at. An order that waits no more, executed or cancelled, keeps its row with the instant
it stopped waiting at. R6.3.4, ADR ordini-a-limite-del-simulato-eseguiti-sugli-scambi-reali.

Revision ID: 0067
Revises: 0066
"""

import sqlalchemy as sa
from alembic import op

revision = "0067"
down_revision = "0066"
branch_labels = None
depends_on = None

APPLICATION_ROLE = "autotrading_app"
TENANT_OF_TRANSACTION = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.create_table(
        "simulated_limit_orders",
        sa.Column("client_order_id", sa.Uuid, primary_key=True),
        sa.Column("tenant_id", sa.Uuid, sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("account_id", sa.Uuid, sa.ForeignKey("simulated_accounts.account_id"), nullable=False),
        sa.Column("coin", sa.Text, nullable=False),
        sa.Column("direction", sa.Text, nullable=False),
        sa.Column("size", sa.Numeric, nullable=False),
        sa.Column("price", sa.Numeric, nullable=False),
        sa.Column("reduce_only", sa.Boolean, nullable=False),
        sa.Column("leverage", sa.Integer, nullable=False),
        sa.Column("fee_rate", sa.Numeric, nullable=False),
        sa.Column("max_leverage", sa.Integer, nullable=False),
        sa.Column("placed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("watched_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("size > 0 AND price > 0", name="simulated_limit_orders_size_and_price_positive"),
    )
    op.create_index(
        "simulated_limit_orders_waiting",
        "simulated_limit_orders",
        ["tenant_id", "account_id"],
        postgresql_where=sa.text("closed_at IS NULL"),
    )
    op.execute("ALTER TABLE simulated_limit_orders ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE simulated_limit_orders FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY simulated_limit_orders_of_tenant ON simulated_limit_orders "
        f"USING (tenant_id = {TENANT_OF_TRANSACTION}) WITH CHECK (tenant_id = {TENANT_OF_TRANSACTION})"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON simulated_limit_orders TO {APPLICATION_ROLE}")


def downgrade() -> None:
    op.drop_table("simulated_limit_orders")
