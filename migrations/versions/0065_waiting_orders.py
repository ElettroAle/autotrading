"""The orders at limit the platform has waiting on the exchange, under row level security, and the price an order sent
at limit waited at, on the orders recorded.

One row per order still on the book, under the identifier the platform gave it: who sent it, its leverage, when its
wait expires, what the exchange executed of it so far and, for an opening, the protection its executions get. A
concluded order leaves the table and is recorded among the orders with the same identifier and its limit price; the
orders recorded before went at the market price and have none. R1.5.6, ADR
ordine-a-limite-in-attesa-registrato-dalla-piattaforma.

Revision ID: 0065
Revises: 0064
"""

import sqlalchemy as sa
from alembic import op

revision = "0065"
down_revision = "0064"
branch_labels = None
depends_on = None

APPLICATION_ROLE = "autotrading_app"
TENANT_OF_TRANSACTION = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.add_column("orders", sa.Column("limit_price", sa.Numeric(), nullable=True))
    op.create_table(
        "waiting_orders",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("tenant_id", sa.Uuid, nullable=False),
        sa.Column("account_id", sa.Uuid, nullable=False),
        sa.Column("origin", sa.Text, nullable=False),
        sa.Column("user_id", sa.Text),
        sa.Column("flow_id", sa.Uuid),
        sa.Column("cycle_planned_at", sa.DateTime(timezone=True)),
        sa.Column("decision_asset", sa.Text),
        sa.Column("coin", sa.Text, nullable=False),
        sa.Column("direction", sa.Text, nullable=False),
        sa.Column("reduce_only", sa.Boolean, nullable=False),
        sa.Column("leverage", sa.Integer, nullable=False),
        sa.Column("size", sa.Numeric, nullable=False),
        sa.Column("price", sa.Numeric, nullable=False),
        sa.Column("filled_size", sa.Numeric, nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("protection_stop", sa.Numeric),
        sa.Column("protection_target", sa.Numeric),
        sa.Column("default_stop_percent", sa.Numeric),
        sa.Column("default_take_profit_percent", sa.Numeric),
        sa.Column("placed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["account_id", "tenant_id"], ["accounts.id", "accounts.tenant_id"]),
        sa.ForeignKeyConstraint(["flow_id", "tenant_id"], ["flows.id", "flows.tenant_id"]),
        sa.CheckConstraint("size > 0 AND price > 0", name="waiting_orders_size_and_price_positive"),
        sa.CheckConstraint("filled_size >= 0 AND filled_size <= size", name="waiting_orders_filled_within_size"),
    )
    op.create_index("waiting_orders_of_account", "waiting_orders", ["tenant_id", "account_id"])
    op.create_index("waiting_orders_of_flow", "waiting_orders", ["tenant_id", "flow_id"])
    op.execute("ALTER TABLE waiting_orders ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE waiting_orders FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY waiting_orders_of_tenant ON waiting_orders "
        f"USING (tenant_id = {TENANT_OF_TRANSACTION}) WITH CHECK (tenant_id = {TENANT_OF_TRANSACTION})"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON waiting_orders TO {APPLICATION_ROLE}")


def downgrade() -> None:
    op.drop_table("waiting_orders")
    op.drop_column("orders", "limit_price")
