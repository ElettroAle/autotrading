"""An execution on the account divided among the quotas of a shared asset enters once for each of its parts, and an
execution of a stop loss or take profit says so in the ledger. R1.1.10, ADR
comandi-liquidazione-e-riconciliazione-sulle-quote.

Revision ID: 0078
Revises: 0077
"""

import sqlalchemy as sa
from alembic import op

revision = "0078"
down_revision = "0077"
branch_labels = None
depends_on = None

WHOLE_EXECUTION = sa.text("'00000000-0000-0000-0000-000000000000'")
FILL_KEY = ["tenant_id", "account_id", "fill_id", "exchange_order_id"]


def upgrade() -> None:
    op.add_column("account_fills", sa.Column("protection", sa.Text))
    op.add_column("account_fills", sa.Column("share_flow_id", sa.Uuid, nullable=False, server_default=WHOLE_EXECUTION))
    op.drop_constraint("account_fills_once", "account_fills")
    op.create_unique_constraint("account_fills_once", "account_fills", [*FILL_KEY, "share_flow_id"])


def downgrade() -> None:
    op.drop_constraint("account_fills_once", "account_fills")
    op.create_unique_constraint("account_fills_once", "account_fills", FILL_KEY)
    op.drop_column("account_fills", "share_flow_id")
    op.drop_column("account_fills", "protection")
