"""The margin mode of the accounts, and of the positions of the simulated exchange: isolated for every row there
already is, so nothing changes for who does not choose.
R6.3.6, ADR margine-isolato-o-in-comune-scelto-per-conto, ADR liquidazione-del-margine-in-comune-sul-simulato.

Revision ID: 0074
Revises: 0073
"""

import sqlalchemy as sa
from alembic import op

revision = "0074"
down_revision = "0073"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("accounts", "simulated_positions"):
        op.add_column(table, sa.Column("margin_mode", sa.Text, nullable=False, server_default=sa.text("'isolated'")))
        op.create_check_constraint(f"{table}_margin_mode", table, "margin_mode IN ('isolated', 'cross')")
    op.add_column(
        "simulated_accounts", sa.Column("cross_assets", sa.JSON, nullable=False, server_default=sa.text("'[]'"))
    )


def downgrade() -> None:
    op.drop_column("simulated_accounts", "cross_assets")
    for table in ("simulated_positions", "accounts"):
        op.drop_column(table, "margin_mode")
