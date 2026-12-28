"""The automatic universe of the assets of a flow: one row per update, under row level security, and the closing reason
of a position whose asset left the universe.

Each update keeps when it happened, the assets it chose and those that entered and left; the latest one is the
universe in force. R7.2.4, ADR universo-automatico-degli-asset-per-volume.

Revision ID: 0071
Revises: 0070
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0071"
down_revision = "0070"
branch_labels = None
depends_on = None

APPLICATION_ROLE = "autotrading_app"
TENANT_OF_TRANSACTION = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"
REASONS = (
    "'agent', 'manual', 'flow_stop', 'account_removal', 'outside_platform', 'stop_loss', 'take_profit', "
    "'protection_missing', 'cash_out', 'emergency', 'liquidation', 'reversal'"
)
NEW_REASONS = "'universe_exit'"


def upgrade() -> None:
    op.create_table(
        "flow_universes",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid, sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("flow_id", sa.Uuid, sa.ForeignKey("flows.id"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("assets", JSONB, nullable=False),
        sa.Column("entered", JSONB, nullable=False),
        sa.Column("exited", JSONB, nullable=False),
        sa.UniqueConstraint("flow_id", "updated_at", name="flow_universes_once"),
    )
    op.create_index("flow_universes_of_flow", "flow_universes", ["tenant_id", "flow_id", "updated_at"])
    op.execute("ALTER TABLE flow_universes ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE flow_universes FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY flow_universes_of_tenant ON flow_universes "
        f"USING (tenant_id = {TENANT_OF_TRANSACTION}) WITH CHECK (tenant_id = {TENANT_OF_TRANSACTION})"
    )
    # The updates are written once, never changed or deleted.
    op.execute(f"GRANT SELECT, INSERT ON flow_universes TO {APPLICATION_ROLE}")
    _reasons(f"{REASONS}, {NEW_REASONS}")


def downgrade() -> None:
    # A position closed for the universe goes back to the reason of a closing of the platform: the agent's.
    op.execute("UPDATE closed_positions SET reason = 'agent' WHERE reason = 'universe_exit'")
    _reasons(REASONS)
    op.drop_table("flow_universes")


def _reasons(known: str) -> None:
    op.drop_constraint("closed_positions_reason_known", "closed_positions", type_="check")
    op.create_check_constraint("closed_positions_reason_known", "closed_positions", f"reason IN ({known})")
