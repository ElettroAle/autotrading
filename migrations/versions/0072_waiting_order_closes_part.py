"""Whether a closing waiting at limit takes only a part of its position.

A closing of a part never closes the position by itself, and what is left of it at its expiry goes to the market only
for what is missing of the part. The orders waiting before the migration are closings of the whole position or
openings. Bug 869, ADR chiusura-parziale-a-limite-seguita-per-la-sola-parte.

Revision ID: 0072
Revises: 0071
"""

import sqlalchemy as sa
from alembic import op

revision = "0072"
down_revision = "0071"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "waiting_orders", sa.Column("closes_part", sa.Boolean(), nullable=False, server_default=sa.text("false"))
    )


def downgrade() -> None:
    op.drop_column("waiting_orders", "closes_part")
