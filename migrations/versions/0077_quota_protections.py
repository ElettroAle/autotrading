"""The protections of the quotas of a shared asset: the quantity each order takes, also on the simulated exchange, and a
level with no order on the exchange, watched by the platform. R1.1.10, ADR stop-delle-quote-sull-exchange-e-sorvegliati.

Revision ID: 0077
Revises: 0076
"""

import sqlalchemy as sa
from alembic import op

revision = "0077"
down_revision = "0076"
branch_labels = None
depends_on = None

SIZED_TABLES = ("flow_protections", "simulated_protections")


def upgrade() -> None:
    for table in SIZED_TABLES:
        op.add_column(table, sa.Column("size", sa.Numeric))
    op.alter_column("flow_protections", "exchange_order_id", existing_type=sa.Text, nullable=True)


def downgrade() -> None:
    op.execute("UPDATE flow_protections SET exchange_order_id = '' WHERE exchange_order_id IS NULL")
    op.alter_column("flow_protections", "exchange_order_id", existing_type=sa.Text, nullable=False)
    for table in SIZED_TABLES:
        op.drop_column(table, "size")
