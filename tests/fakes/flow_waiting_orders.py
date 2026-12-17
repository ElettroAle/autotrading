"""Fake of the orders at limit of the flows as their state shows them: read from those the platform has waiting."""

from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.flows.waiting_order import FlowWaitingOrder
from autotrading.domain.orders.waiting_order import WaitingOrder
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.waiting_orders import WaitingOrderStore


class InMemoryFlowWaitingOrdersAdapter:
    """Bound to one tenant, like the real adapter under row level security."""

    def __init__(self, store: WaitingOrderStore, tenant_id: TenantId) -> None:
        self._store = store
        self._tenant_id = tenant_id

    def waiting_of(self, flow_id: FlowId) -> tuple[FlowWaitingOrder, ...]:
        return tuple(
            _flow_order_of(order)
            for tenant_id, order in self._store.orders
            if tenant_id == self._tenant_id and order.flow_id == flow_id.value
        )


def _flow_order_of(waiting: WaitingOrder) -> FlowWaitingOrder:
    order = waiting.order
    return FlowWaitingOrder(
        order.coin,
        TradeSide(order.direction.value),
        waiting.is_opening,
        order.price,
        order.size,
        waiting.filled_size,
        waiting.leverage,
        waiting.expires_at,
    )
