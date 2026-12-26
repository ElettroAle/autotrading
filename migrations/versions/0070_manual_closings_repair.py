"""The manual closings whose executions were left without a flow go back to the flow of the position they closed.

Bug 835, ADR riparazione-delle-chiusure-manuali-non-attribuite. Before ADR
riconciliazione-prima-di-togliere-un-asset-dal-flusso a position closed by hand whose asset left its flow before the
reconciliation read the closing left the execution of the closing without a flow: the ledger of the flow kept waiting
for the position and its cycles paused the flow. The closing is told apart by the data alone: a reduce-only manual order
without a flow, with an execution of no flow, that a position of the same tenant, account and asset closed by a manual
command at the instant the order executed. An order that matches more than one closed position stays as it is.

Revision ID: 0070
Revises: 0069
"""

import runpy
from pathlib import Path

from alembic import op

revision = "0070"
down_revision = "0069"
branch_labels = None
depends_on = None

# The totals are summed again with the statements of the repair of Bug 684, over the flows in repaired_flows.
FLOW_CLOSINGS_REPAIR = runpy.run_path(str(Path(__file__).with_name("0055_flow_closings_repair.py")))
TABLES: tuple[str, ...] = FLOW_CLOSINGS_REPAIR["TABLES"]
TOTALS_SUMMED_AGAIN: tuple[str, ...] = (
    FLOW_CLOSINGS_REPAIR["TOTALS_OF_TOUCHED_FLOWS"],
    FLOW_CLOSINGS_REPAIR["POSITIONS_OF_TOUCHED_FLOWS_FROM_ZERO"],
    FLOW_CLOSINGS_REPAIR["POSITIONS_OF_TOUCHED_FLOWS"],
)

# 'manual' is the name the history of the closed positions saves the reason of a closing by a manual command with. A
# manual closing whose executions the ledger already gave to a flow is not left without a flow, and stays as it is.
MANUAL_CLOSINGS_LEFT_WITHOUT_FLOW = """
INSERT INTO repaired_manual_closings (order_id, tenant_id, flow_id)
SELECT orders.id, orders.tenant_id, (array_agg(closed_positions.flow_id))[1]
FROM orders
JOIN closed_positions
    ON closed_positions.tenant_id = orders.tenant_id
    AND closed_positions.asset = orders.coin
    AND closed_positions.closed_at = orders.executed_at
    AND closed_positions.reason = 'manual'
JOIN flows
    ON flows.id = closed_positions.flow_id
    AND flows.tenant_id = closed_positions.tenant_id
    AND flows.account_id = orders.account_id
WHERE orders.origin = 'MANUAL' AND orders.flow_id IS NULL AND orders.reduce_only
    AND EXISTS (
        SELECT 1
        FROM account_fills
        WHERE account_fills.order_id = orders.id
            AND account_fills.tenant_id = orders.tenant_id
            AND account_fills.flow_id IS NULL
    )
GROUP BY orders.id, orders.tenant_id
HAVING count(*) = 1
"""

# The executions had no flow: only the flows they go back to change their totals.
TOUCHED_FLOWS = """
INSERT INTO repaired_flows (flow_id, tenant_id)
SELECT DISTINCT flow_id, tenant_id
FROM repaired_manual_closings
"""

# An execution of an order of its flow, as the ledger records it (ADR 0063).
EXECUTIONS_TO_THEIR_FLOW = """
UPDATE account_fills
SET flow_id = repaired_manual_closings.flow_id, kind = 'ordine_flusso'
FROM repaired_manual_closings
WHERE account_fills.order_id = repaired_manual_closings.order_id
    AND account_fills.tenant_id = repaired_manual_closings.tenant_id
    AND account_fills.flow_id IS NULL
"""

ORDERS_TO_THEIR_FLOW = """
UPDATE orders
SET flow_id = repaired_manual_closings.flow_id
FROM repaired_manual_closings
WHERE orders.id = repaired_manual_closings.order_id AND orders.tenant_id = repaired_manual_closings.tenant_id
"""


def upgrade() -> None:
    # Row level security forced on the tables hides every row from the owner too, without a tenant: the closings of
    # every tenant are repaired only while it is lifted, inside the transaction of the migration.
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
    op.execute("CREATE TEMPORARY TABLE repaired_manual_closings (order_id uuid, tenant_id uuid, flow_id uuid)")
    op.execute("CREATE TEMPORARY TABLE repaired_flows (flow_id uuid, tenant_id uuid)")
    for statement in (
        MANUAL_CLOSINGS_LEFT_WITHOUT_FLOW,
        TOUCHED_FLOWS,
        EXECUTIONS_TO_THEIR_FLOW,
        ORDERS_TO_THEIR_FLOW,
        *TOTALS_SUMMED_AGAIN,
    ):
        op.execute(statement)
    op.execute("DROP TABLE repaired_flows")
    op.execute("DROP TABLE repaired_manual_closings")
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")


def downgrade() -> None:
    # The executions are not left without a flow again: a manual closing belongs to the flow of the position it closed.
    pass
