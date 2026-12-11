"""How the orders of the agent go to the exchange, on each configuration version: the execution and, at limit only, the
minutes an order waits before the rest goes at market.

The versions saved before read at market, as their orders went, with no wait. The columns belong to the versions,
already under row level security. R1.5.6, ADR esecuzione-a-limite-nella-configurazione-del-flusso.

Revision ID: 0064
Revises: 0063
"""

import sqlalchemy as sa
from alembic import op

revision = "0064"
down_revision = "0063"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("flow_versions", sa.Column("execution", sa.Text(), nullable=False, server_default="market"))
    op.add_column("flow_versions", sa.Column("limit_wait_minutes", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("flow_versions", "limit_wait_minutes")
    op.drop_column("flow_versions", "execution")
