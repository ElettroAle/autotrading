"""The state of the flows of a tenant read now, as the summary, the statistics and the ranking read it (R1.6.1)."""

from autotrading.application.flows.ports import AccountActivityPort, FlowRepositoryPort, OpenPositionRecords
from autotrading.application.flows.read_flow_state import ReadFlowStateUseCase
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.exit_plan_repository import ExitPlanStore, InMemoryExitPlanRepositoryAdapter
from tests.fakes.flow_ledger import InMemoryFlowLedgerAdapter
from tests.fakes.flow_protection_levels import InMemoryFlowProtectionLevelsAdapter
from tests.fakes.flow_repository import FlowStore
from tests.fakes.flow_waiting_orders import InMemoryFlowWaitingOrdersAdapter
from tests.fakes.protection_repository import ProtectionStore
from tests.fakes.waiting_orders import WaitingOrderStore
from tests.fakes.watched_positions import InMemoryWatchedPositionsAdapter, WatchedPositionStore
from tests.support.activity import account_readings
from tests.support.closings import closing_readings


def a_flow_state_reader(
    flows: FlowRepositoryPort,
    activity: AccountActivityPort,
    ledger: InMemoryFlowLedgerAdapter,
    tenant_id: TenantId,
) -> ReadFlowStateUseCase:
    """The state from the account the exchange shows and the totals of the ledger, with no exit plan, protection,
    watched position, waiting order nor closing recorded."""
    return ReadFlowStateUseCase(
        flows,
        account_readings(activity),
        ledger,
        OpenPositionRecords(
            InMemoryExitPlanRepositoryAdapter(ExitPlanStore(), tenant_id),
            InMemoryFlowProtectionLevelsAdapter(ProtectionStore(), tenant_id),
            InMemoryWatchedPositionsAdapter(WatchedPositionStore(), FlowStore(), tenant_id),
            InMemoryFlowWaitingOrdersAdapter(WaitingOrderStore(), tenant_id),
        ),
        closing_readings(tenant_id),
    )
