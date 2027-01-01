"""The closing of the quota of a flow on a shared asset (R1.1.10, ADR aperture-e-chiusure-di-un-flusso-sulla-sua-quota):
sent on the opposite side, not reduce only, with its PnL measured from the entry price of the quota.
"""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.execution import Execution
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.limit_order import LimitPlacement
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.market_depth import DepthLevel, MarketDepth
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.order import Order, OrderOrigin, OrderRequest, OrderSource
from autotrading.domain.orders.order_outcome import OrderOutcome
from autotrading.domain.orders.rejection import Rejection
from autotrading.domain.orders.slippage import Slippage
from autotrading.domain.orders.waiting_order import WaitingOrder

SLIPPAGE = Slippage.percent(Decimal(2))
BOOK = MarketDepth(bids=(DepthLevel(Decimal(119), Decimal(50)),), asks=(DepthLevel(Decimal(121), Decimal(50)),))
MARKET = Market("SOL", 20, 2, Decimal(120), Decimal(10), depth=BOOK)
QUOTA = HeldPosition("SOL", Direction.LONG, Decimal(10), 2, Decimal(100), quota=True)
AT = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
EXECUTION = Execution(Decimal(10), Decimal(120), Decimal(1), Decimal(7), AT)


def test_a_quota_closes_on_the_opposite_side_and_not_reduce_only() -> None:
    order = QUOTA.closing_order(SLIPPAGE)

    assert (order.direction, order.size, order.reduce_only, order.quota_entry_price) == (
        Direction.SHORT,
        Decimal(10),
        False,
        Decimal(100),
    )
    assert (order.closes, order.is_buy) == (True, False)


def test_a_position_of_the_account_still_closes_reduce_only() -> None:
    position = HeldPosition("SOL", Direction.LONG, Decimal(10), 2, Decimal(100))

    order = position.closing_order(SLIPPAGE, Decimal(4))

    assert (order.direction, order.size, order.reduce_only, order.quota_entry_price) == (
        Direction.LONG,
        Decimal(4),
        True,
        None,
    )
    assert order.closes


def test_an_opening_does_not_close() -> None:
    assert not MarketOrder.opening("SOL", Direction.SHORT, Decimal(1), SLIPPAGE).closes


@pytest.mark.parametrize(("quota_side", "gain"), [(Direction.LONG, 200), (Direction.SHORT, -200)])
def test_the_flow_realizes_from_the_entry_of_its_quota(quota_side: Direction, gain: int) -> None:
    held = HeldPosition("SOL", quota_side, Decimal(10), 2, Decimal(100), quota=True)
    closing = held.closing_order(SLIPPAGE)
    order = Order.executed(OrderRequest(uuid4(), OrderSource(OrderOrigin.FLOW), 2, closing), EXECUTION)

    assert order.flow_execution is not None
    assert (order.flow_execution.realized_pnl, order.execution) == (Decimal(gain), EXECUTION)
    assert OrderOutcome.of(order).realized_pnl == Decimal(gain)


def test_a_reduce_only_order_keeps_the_pnl_of_the_exchange() -> None:
    order = MarketOrder("SOL", Direction.LONG, Decimal(10), SLIPPAGE, reduce_only=True)

    assert order.flow_execution(EXECUTION) == EXECUTION


def test_a_refused_order_has_no_execution_of_the_flow() -> None:
    request = OrderRequest(uuid4(), OrderSource(OrderOrigin.FLOW), 2, QUOTA.closing_order(SLIPPAGE))

    assert Order.rejected(request, Rejection.of("Insufficient margin")).flow_execution is None


def test_a_quota_closes_at_limit_on_the_opposite_side_for_its_own_size() -> None:
    placement = LimitPlacement.closing(QUOTA)
    order = placement.order_on(MARKET)

    assert (placement.direction, placement.reduce_only, placement.closes_part, placement.closes) == (
        Direction.SHORT,
        False,
        False,
        True,
    )
    assert (order.size, order.reduce_only, order.quota_entry_price, order.is_buy) == (
        Decimal(10),
        False,
        Decimal(100),
        False,
    )
    assert order.closes


def test_a_part_of_a_quota_waits_at_limit_as_a_part() -> None:
    assert LimitPlacement.closing(QUOTA, Decimal(4)).closes_part


def test_a_waiting_closing_of_a_quota_is_not_an_opening_and_keeps_its_entry_price() -> None:
    limit = LimitPlacement.closing(QUOTA).order_on(MARKET)
    waiting = WaitingOrder(uuid4(), OrderSource(OrderOrigin.FLOW), 2, limit, AT)

    assert not waiting.is_opening
    assert waiting.request(SLIPPAGE).market_order.quota_entry_price == Decimal(100)
