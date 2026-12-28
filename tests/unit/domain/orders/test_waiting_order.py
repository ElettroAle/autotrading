from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.execution import Execution
from autotrading.domain.orders.flow_link import FlowLink
from autotrading.domain.orders.flow_order import FlowOpening
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.order import OrderOrigin, OrderSource, OrderStatus
from autotrading.domain.orders.protection_request import ProtectionRequest
from autotrading.domain.orders.slippage import Slippage
from autotrading.domain.orders.waiting_order import WAITING, WaitingOrder

SENT_AT = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
FLOW_ID = uuid4()
SOURCE = OrderSource(OrderOrigin.FLOW, flow=FlowLink(FLOW_ID, SENT_AT, "BTC"))
PROTECTION = ProtectionRequest(None, None, Decimal(10), None)


def waiting(*, reduce_only: bool = False, filled: Decimal = Decimal(0)) -> WaitingOrder:
    order = LimitOrder("BTC", Direction.LONG, Decimal("0.002"), Decimal(90000), reduce_only=reduce_only)
    return WaitingOrder(
        uuid4(), SOURCE, 2, order, SENT_AT + timedelta(minutes=240), None if reduce_only else PROTECTION, filled
    )


def test_a_waiting_order_closes_no_part_unless_it_says_so() -> None:
    closing = waiting(reduce_only=True)

    assert not waiting().closes_part
    assert not closing.closes_part
    assert WaitingOrder(closing.account_id, SOURCE, 2, closing.order, closing.expires_at, closes_part=True).closes_part


def test_a_waiting_order_is_told_as_waiting() -> None:
    assert WAITING == "in attesa"


def test_a_waiting_order_carries_the_identifier_and_the_flow_of_its_limit_order() -> None:
    order = waiting()

    assert order.id == order.order.id
    assert order.flow_id == FLOW_ID


def test_an_order_that_does_not_only_reduce_is_an_opening() -> None:
    assert waiting().is_opening
    assert not waiting(reduce_only=True).is_opening


def test_what_is_left_to_execute_is_the_size_less_what_the_exchange_executed() -> None:
    assert waiting(filled=Decimal("0.0005")).unfilled_size == Decimal("0.0015")


def test_an_execution_read_from_the_exchange_replaces_the_size_executed_so_far() -> None:
    assert waiting().filled(Decimal("0.001")).filled_size == Decimal("0.001")


def test_the_request_of_a_waiting_order_carries_its_limit_price_and_its_identifier() -> None:
    order = waiting()

    request = order.request(Slippage.default())

    assert request.limit_price == Decimal(90000)
    assert request.market_order.id == order.id
    assert (request.account_id, request.source, request.leverage) == (order.account_id, SOURCE, 2)
    assert (request.market_order.coin, request.market_order.size) == ("BTC", Decimal("0.002"))
    assert request.market_order.reduce_only is False


REVERSAL = FlowOpening("BTC", Direction.SHORT, Decimal(180), 3, PROTECTION)


def executed(size: str) -> Execution:
    return Execution(Decimal(size), Decimal(90000), Decimal("0.03"), Decimal(0), SENT_AT)


def test_the_closing_of_a_reversal_carries_the_opening_that_follows_it() -> None:
    closing = waiting(reduce_only=True)

    assert closing.following is None
    assert closing.followed_by(REVERSAL).following == REVERSAL


def test_a_wait_is_over_from_the_instant_it_expires() -> None:
    order = waiting()

    assert not order.expired_at(order.expires_at - timedelta(seconds=1))
    assert order.expired_at(order.expires_at)


def test_what_is_left_after_a_reading_is_the_size_less_what_the_exchange_read() -> None:
    order = waiting()

    assert order.left_after(None) == Decimal("0.002")
    assert order.left_after(executed("0.0005")) == Decimal("0.0015")
    assert order.left_after(executed("0.002")) == Decimal(0)


def test_only_an_execution_beyond_what_is_remembered_is_new() -> None:
    order = waiting(filled=Decimal("0.001"))

    assert not order.has_new_executions(None)
    assert not order.has_new_executions(executed("0.001"))
    assert order.has_new_executions(executed("0.0015"))


def test_the_protection_of_an_opening_covers_the_position_its_order_opens() -> None:
    opening = waiting().protected_opening

    assert opening == FlowOpening("BTC", Direction.LONG, Decimal(180), 2, PROTECTION)
    assert waiting(reduce_only=True).protected_opening is None


def test_a_concluded_order_is_recorded_with_what_the_exchange_executed_at_its_price() -> None:
    order = waiting()

    recorded = order.concluded(Slippage.default(), executed("0.001"))

    assert (recorded.id, recorded.status) == (order.id, OrderStatus.PARTIALLY_FILLED)
    assert recorded.execution == executed("0.001")
    assert recorded.request.limit_price == Decimal(90000)


def test_a_concluded_order_the_exchange_executed_nothing_of_is_cancelled() -> None:
    recorded = waiting().concluded(Slippage.default(), None)

    assert recorded.status is OrderStatus.CANCELLED
    assert recorded.execution is None
