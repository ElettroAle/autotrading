"""The type of event of each notification of the bell, by which the messages of an agent are counted in the last hour.

Empty for the notifications kept before and for the test notification, which is no event: the count starts with this
revision. The column belongs to the bell, already under row level security. R6.6.2, ADR
messaggio-di-un-agente-come-tipo-di-evento-del-conto.

Revision ID: 0063
Revises: 0062
"""

import sqlalchemy as sa
from alembic import op

revision = "0063"
down_revision = "0062"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("inbox_notifications", sa.Column("event", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("inbox_notifications", "event")
