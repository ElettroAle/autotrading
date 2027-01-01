from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import Engine, func, select

from autotrading.adapters.outbound.sqlalchemy.tables import flow_protections, orders, waiting_orders
from autotrading.domain.flows.closed_position import CloseReason
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.ledger import PlatformOrder, PlatformOrders
from autotrading.domain.orders.order import OrderOrigin
from autotrading.domain.tenancy.tenant_id import TenantId


class SqlAlchemyPlatformOrdersAdapter:
    """The client order ids of the orders the platform recorded on an account, with their flow (ADR 0044, ADR 0063).

    The orders of the verification procedure and of the manual commands have no flow (ADR 0050), the closings of a
    flow at a command of its user carry the flow they close (ADR chiusure-dei-flussi-con-il-flusso-nell-ordine); the
    origin tells the orders of the verification procedure apart, since they belong to no flow (Bug 165, ADR 0075). The
    stop loss and take profit placed for a flow, removed ones included, are orders of the flow that close its position
    (R3.1.2, ADR chiusure-per-protezione-nello-storico). An order at limit still waiting on the exchange is known from
    the moment it is sent, with its flow, so its executions are never without one (R1.5.6, ADR
    ordine-a-limite-in-attesa-registrato-dalla-piattaforma).
    """

    def __init__(self, engine: Engine, tenant_id: TenantId) -> None:
        self._engine = engine
        self._tenant_id = tenant_id

    def orders_among(self, account_id: UUID, order_ids: Iterable[UUID]) -> PlatformOrders:
        wanted = list(order_ids)
        if not wanted:
            return {}
        query = select(orders.c.id, orders.c.flow_id, orders.c.origin, orders.c.leverage).where(
            orders.c.account_id == account_id, orders.c.id.in_(wanted)
        )
        protections = select(
            flow_protections.c.client_order_id, flow_protections.c.flow_id, flow_protections.c.kind
        ).where(flow_protections.c.account_id == account_id, flow_protections.c.client_order_id.in_(wanted))
        waiting = select(waiting_orders.c.id, waiting_orders.c.flow_id, waiting_orders.c.leverage).where(
            waiting_orders.c.account_id == account_id, waiting_orders.c.id.in_(wanted)
        )
        with self._engine.begin() as connection:
            # Local to the transaction: a pooled connection never carries the tenant of a previous request.
            connection.execute(select(func.set_config("app.tenant_id", str(self._tenant_id.value), True)))
            rows = connection.execute(query).all()
            protection_rows = connection.execute(protections).all()
            waiting_rows = connection.execute(waiting).all()
        sent = {
            order_id: PlatformOrder(
                None if flow_id is None else FlowId(flow_id),
                verification=origin == OrderOrigin.VERIFICATION.name,
                leverage=leverage,
            )
            for order_id, flow_id, origin, leverage in rows
        }
        placed = {
            order_id: PlatformOrder(FlowId(flow_id), protection=CloseReason[kind.upper()])
            for order_id, flow_id, kind in protection_rows
        }
        # A concluded order is recorded under the identifier it waited with: the recorded order is the one that counts.
        waiting_orders_known = waiting_platform_orders(
            (order_id, flow_id, leverage) for order_id, flow_id, leverage in waiting_rows
        )
        return waiting_orders_known | sent | placed


def waiting_platform_orders(rows: Iterable[tuple[UUID, UUID | None, int]]) -> dict[UUID, PlatformOrder]:
    """The orders still waiting on the exchange, each with the flow that sent it."""
    return {
        order_id: PlatformOrder(None if flow_id is None else FlowId(flow_id), leverage=leverage)
        for order_id, flow_id, leverage in rows
    }
