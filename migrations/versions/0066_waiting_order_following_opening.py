"""The opening that follows the closing of a reversal waiting at limit.

A closing at limit that reverses a position carries the opening on the opposite side to send once the position is
closed: its value and its leverage, with its protection in the columns a closing leaves empty. R1.5.6, ADR
ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti.

Revision ID: 0066
Revises: 0065
"""

import sqlalchemy as sa
from alembic import op

revision = "0066"
down_revision = "0065"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("waiting_orders", sa.Column("following_value", sa.Numeric(), nullable=True))
    op.add_column("waiting_orders", sa.Column("following_leverage", sa.Integer(), nullable=True))
    op.create_check_constraint(
        "waiting_orders_following_whole",
        "waiting_orders",
        "(following_value IS NULL) = (following_leverage IS NULL)",
    )


def downgrade() -> None:
    op.drop_constraint("waiting_orders_following_whole", "waiting_orders")
    op.drop_column("waiting_orders", "following_leverage")
    op.drop_column("waiting_orders", "following_value")
