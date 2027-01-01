"""The account a modification reconciles before it removes an asset of a flow, on the fake adapters (Bug 834, ADR
riconciliazione-prima-di-togliere-un-asset-dal-flusso): what the exchange shows, the ledger, and the worker that
records it."""

from datetime import timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from autotrading.application.flows.modify_flow import AssetRemovalPorts
from autotrading.application.flows.ports import FlowRepositoryPort
from autotrading.application.flows.record_account_executions import RecordAccountExecutionsUseCase
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.ledger import FlowTotals
from tests.fakes.account_activity import FakeAccountActivityAdapter
from tests.fakes.flow_ledger import InMemoryFlowLedgerAdapter
from tests.fakes.ledger_recording import FakeLedgerRecordingAdapter
from tests.fakes.platform_orders import InMemoryPlatformOrdersAdapter
from tests.support.activity import READ_AT, a_fill

OPENED_AT = READ_AT - timedelta(minutes=10)


class AssetRemoval:
    """The orders and the ledger are new, or those of the platform of a scenario."""

    def __init__(
        self,
        flows: FlowRepositoryPort,
        activity: FakeAccountActivityAdapter,
        orders: InMemoryPlatformOrdersAdapter | None = None,
        ledger: InMemoryFlowLedgerAdapter | None = None,
    ) -> None:
        self.activity = activity
        self.orders = orders or InMemoryPlatformOrdersAdapter()
        self.ledger = ledger or InMemoryFlowLedgerAdapter()
        self.recording = FakeLedgerRecordingAdapter(
            RecordAccountExecutionsUseCase(flows, activity, self.orders, self.ledger, activity)
        )
        self.ports = AssetRemovalPorts(activity, self.recording, self.ledger)

    def opened(self, account_id: UUID, flow_id: FlowId, asset: str, size: Decimal) -> None:
        """An opening of the flow already recorded: its ledger expects the position, then the recording is forgotten."""
        order_id = uuid4()
        self.orders.add(order_id, account_id, flow_id)
        opening = a_fill(asset, order_id, size=size, fill_id=f"apertura-{asset}", executed_at=OPENED_AT)
        self.activity.executions.setdefault(account_id, []).append(opening)
        self.recording.record(account_id)
        self.recording.recorded.clear()

    def closed_by_hand(self, account_id: UUID, flow_id: FlowId, asset: str, realized_pnl: Decimal) -> None:
        """A manual closing, an order without flow, executed on the exchange and not recorded yet (ADR 0061)."""
        order_id = uuid4()
        self.orders.add(order_id, account_id, None)
        expected = self.totals(flow_id).expected(asset)
        closing = a_fill(
            asset,
            order_id,
            size=-expected,
            realized_pnl=realized_pnl,
            start_position=expected,
            fill_id=f"chiusura-{asset}",
        )
        self.activity.executions.setdefault(account_id, []).append(closing)

    def totals(self, flow_id: FlowId) -> FlowTotals:
        return self.ledger.totals_of((flow_id,)).get(flow_id) or FlowTotals(flow_id)
