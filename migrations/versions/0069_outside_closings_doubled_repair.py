"""The closings outside the platform recorded for a position the platform had closed already leave the history.

Bug 825, ADR riparazione-delle-chiusure-doppie-fuori-dalla-piattaforma. Before ADR
chiusure-fuori-dalla-piattaforma-riconosciute-sulle-righe-del-registro a reconciliation running while another one of the
same account had recorded the executions of a closing by an order of the platform found the position gone without an
order of the platform, and recorded it a second time as closed outside the platform. The double is told apart by the
data alone: a closing outside the platform of the same tenant, flow, asset and opening instant as a closing with another
reason. The ledger and the totals of the flows never held it: a closing outside the platform writes no ledger row.

Revision ID: 0069
Revises: 0068
"""

from alembic import op

revision = "0069"
down_revision = "0068"
branch_labels = None
depends_on = None

# 'outside_platform' is the name the history of the closed positions saves the reason of a closing outside the platform
# with.
CLOSINGS_RECORDED_TWICE = """
DELETE FROM closed_positions AS doubled
WHERE doubled.reason = 'outside_platform'
    AND EXISTS (
        SELECT 1
        FROM closed_positions AS closed
        WHERE closed.tenant_id = doubled.tenant_id
            AND closed.flow_id = doubled.flow_id
            AND closed.asset = doubled.asset
            AND closed.opened_at = doubled.opened_at
            AND closed.reason <> 'outside_platform'
    )
"""


def upgrade() -> None:
    # Row level security forced on the table hides every row from the owner too, without a tenant: the history of every
    # tenant is repaired only while it is lifted, inside the transaction of the migration.
    op.execute("ALTER TABLE closed_positions NO FORCE ROW LEVEL SECURITY")
    op.execute(CLOSINGS_RECORDED_TWICE)
    op.execute("ALTER TABLE closed_positions FORCE ROW LEVEL SECURITY")


def downgrade() -> None:
    # The doubles are not restored: they were never positions of the flow.
    pass
