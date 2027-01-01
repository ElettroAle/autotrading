"""The entry price of the quota an order closes on a shared asset: such an order is not reduce only, and the entry price
tells it apart from an opening and measures its PnL. Empty for every other order. R1.1.10, ADR
aperture-e-chiusure-di-un-flusso-sulla-sua-quota.

Revision ID: 0076
Revises: 0075
"""

import sqlalchemy as sa
from alembic import op

revision = "0076"
down_revision = "0075"
branch_labels = None
depends_on = None

TABLES = ("orders", "waiting_orders")


def upgrade() -> None:
    for table in TABLES:
        op.add_column(table, sa.Column("quota_entry_price", sa.Numeric))


def downgrade() -> None:
    for table in TABLES:
        op.drop_column(table, "quota_entry_price")
