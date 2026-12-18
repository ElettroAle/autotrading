"""Fake of the openings of the flows, read from the orders the platform recorded, as the real adapter does."""

from decimal import Decimal

from autotrading.domain.flows.closed_position import PositionEnd
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.stop_outcome import PositionOpening
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.orders.execution import Execution
from autotrading.domain.orders.flow_link import FlowLink
from autotrading.domain.orders.order import Order, OrderStatus
from tests.fakes.order_repository import InMemoryOrderRepositoryAdapter

EXECUTED = (OrderStatus.FILLED, OrderStatus.PARTIALLY_FILLED)


class InMemoryFlowOpeningsAdapter:
    """The last executed opening of a flow on an asset, with every part executed in its cycle on its side (ADR
    apertura-del-flusso-come-somma-degli-ordini-dello-stesso-ciclo)."""

    def __init__(self, orders: InMemoryOrderRepositoryAdapter) -> None:
        self._orders = orders

    def last_opening(self, flow_id: FlowId, asset: str) -> PositionOpening | None:
        openings = [order for order in self._orders.orders if _opens(order, flow_id, asset)]
        if not openings:
            return None
        last = openings[-1]
        return _opening_of([order for order in openings if _same_opening(order, last)])


def _opens(order: Order, flow_id: FlowId, asset: str) -> bool:
    link = order.request.source.flow
    return (
        link is not None
        and link.flow_id == flow_id.value
        and order.request.market_order.coin == asset
        and not order.request.market_order.reduce_only
        and order.status in EXECUTED
        and order.execution is not None
    )


def _link_of(order: Order) -> FlowLink:
    link = order.request.source.flow
    assert link is not None
    return link


def _execution_of(order: Order) -> Execution:
    assert order.execution is not None
    return order.execution


def _same_opening(order: Order, last: Order) -> bool:
    same_side = order.request.market_order.direction is last.request.market_order.direction
    return _link_of(order).cycle_planned_at == _link_of(last).cycle_planned_at and same_side


def _opening_of(parts: list[Order]) -> PositionOpening:
    latest = max(parts, key=lambda part: _execution_of(part).executed_at)
    size = sum((_execution_of(part).filled_size for part in parts), Decimal(0))
    value = sum((_execution_of(part).value for part in parts), Decimal(0))
    margin = sum((_execution_of(part).value / part.request.leverage for part in parts), Decimal(0))
    fee = sum((_execution_of(part).fee for part in parts), Decimal(0))
    started_at = min(_execution_of(part).executed_at for part in parts)
    end = PositionEnd(value / size, started_at, _link_of(latest).cycle_planned_at)
    side = TradeSide(latest.request.market_order.direction.value)
    return PositionOpening(side, latest.request.leverage, margin, end, fee)
