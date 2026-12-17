from typing import cast

from sqlalchemy import Engine, func, select

from autotrading.adapters.outbound.sqlalchemy.tables import waiting_orders
from autotrading.adapters.outbound.sqlalchemy.waiting_order_repository import _WaitingOrderRow
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.flows.waiting_order import FlowWaitingOrder
from autotrading.domain.tenancy.tenant_id import TenantId


class SqlAlchemyFlowWaitingOrdersAdapter:
    """The orders at limit of the flows of one tenant still waiting on the exchange, read from those the platform
    remembers, under row level security (R1.5.6, R1.6.1, ADR ordine-a-limite-in-attesa-registrato-dalla-piattaforma).
    """

    def __init__(self, engine: Engine, tenant_id: TenantId) -> None:
        self._engine = engine
        self._tenant_id = tenant_id

    def waiting_of(self, flow_id: FlowId) -> tuple[FlowWaitingOrder, ...]:
        query = (
            select(waiting_orders)
            .where(waiting_orders.c.flow_id == flow_id.value)
            .order_by(waiting_orders.c.placed_at, waiting_orders.c.id)
        )
        with self._engine.begin() as connection:
            # Local to the transaction: a pooled connection never carries the tenant of a previous request.
            connection.execute(select(func.set_config("app.tenant_id", str(self._tenant_id.value), True)))
            rows = connection.execute(query).mappings().all()
        return tuple(flow_waiting_order_of(cast("_WaitingOrderRow", row)) for row in rows)


def flow_waiting_order_of(row: _WaitingOrderRow) -> FlowWaitingOrder:
    return FlowWaitingOrder(
        row["coin"],
        TradeSide(row["direction"]),
        not row["reduce_only"],
        row["price"],
        row["size"],
        row["filled_size"],
        row["leverage"],
        row["expires_at"],
    )
