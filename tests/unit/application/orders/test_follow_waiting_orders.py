"""The orders at limit the platform has waiting on the exchange, followed until each is concluded (R1.5.6, ADR
ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from autotrading.application.orders.errors import OrderExchangeUnavailableError
from autotrading.application.orders.follow_flow_orders import FlowOrderFollowers
from autotrading.application.orders.follow_waiting_orders import (
    FollowWaitingOrdersCommand,
    WaitingEnd,
)
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.flow_link import FlowLink
from autotrading.domain.orders.flow_order import FlowOpening
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.market_depth import DepthLevel, MarketDepth
from autotrading.domain.orders.order import Order, OrderOrigin, OrderSource, OrderStatus
from autotrading.domain.orders.protection_kind import ProtectionKind
from autotrading.domain.orders.protection_order import ProtectionOrder
from autotrading.domain.orders.protection_request import ProtectionRequest
from autotrading.domain.orders.slippage import Slippage
from autotrading.domain.orders.waiting_order import WaitingOrder
from tests.fakes.cycles import FakeClockAdapter, InMemoryAccountReconciliationLockAdapter
from tests.fakes.flow_closing_recorder import FakeFlowClosingRecorderAdapter
from tests.fakes.order_exchange import LIMIT_FEE, REALIZED_ON_CLOSE, FakeOrderExchangeAdapter
from tests.fakes.order_rejected_notices import FakeOrderRejectedNoticeAdapter
from tests.fakes.order_repository import InMemoryOrderRepositoryAdapter
from tests.fakes.position_opened_notices import FakePositionOpenedNoticeAdapter
from tests.fakes.protection_exchange import FakeProtectionExchangeAdapter
from tests.fakes.protection_repository import InMemoryProtectionRepositoryAdapter, ProtectionStore
from tests.fakes.trading_access import TENANT, FakeTradingAccessAdapter
from tests.fakes.waiting_orders import InMemoryWaitingOrderRepositoryAdapter, WaitingOrderStore
from tests.support.exchange_connections import connection_of
from tests.support.trading import HYPERLIQUID, new_access
from tests.support.waiting_orders import WaitingOrdersWorker

SENT_AT = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
EXPIRES_AT = SENT_AT + timedelta(minutes=240)
SLIPPAGE = Slippage.percent(Decimal(2))
ACCOUNT = uuid4()
FLOW = uuid4()
SOURCE = OrderSource(OrderOrigin.FLOW, flow=FlowLink(FLOW, SENT_AT, "BTC"))
PROTECTION = ProtectionRequest(Decimal(81000), Decimal(99000), Decimal(10), None)
LIMIT_PRICE = Decimal(90000)
MARKET_PRICE = Decimal(90100)
MARKET_FEE = Decimal("0.04")
SIZE = Decimal("0.002")
HALF = Decimal("0.001")
REFUSED_STOP = "Invalid TP/SL price. asset=0"
BOOK = MarketDepth(bids=(DepthLevel(LIMIT_PRICE, Decimal(2)),), asks=(DepthLevel(Decimal(90010), Decimal(2)),))


class RecordingExclusion:
    """The exclusion of the accounts, with every account a run held."""

    def __init__(self) -> None:
        self.lock = InMemoryAccountReconciliationLockAdapter()
        self.held: list[UUID] = []

    @contextmanager
    def hold(self, account_id: UUID) -> Iterator[None]:
        with self.lock.hold(account_id):
            self.held.append(account_id)
            yield

    def free(self, account_id: UUID) -> bool:
        with self.lock.try_hold(account_id) as free:
            return free


class Bench:
    def __init__(self) -> None:
        self.exchange = FakeOrderExchangeAdapter()
        self.exchange.markets["BTC"] = replace(self.exchange.markets["BTC"], mid_price=LIMIT_PRICE)
        self.exchange.fill_at = (MARKET_PRICE, MARKET_FEE)
        self.protection_exchange = FakeProtectionExchangeAdapter()
        self.protections = ProtectionStore()
        self.store = WaitingOrderStore({FLOW: "Alfa"}.get)
        self.waiting_orders = InMemoryWaitingOrderRepositoryAdapter(self.store, TENANT)
        self.orders = InMemoryOrderRepositoryAdapter()
        self.accesses = FakeTradingAccessAdapter()
        self.access = new_access()
        self.accesses.accesses[ACCOUNT] = self.access
        self.clock = FakeClockAdapter(SENT_AT + timedelta(minutes=1))
        self.exclusion = RecordingExclusion()
        self.rejected = FakeOrderRejectedNoticeAdapter()
        self.opened = FakePositionOpenedNoticeAdapter()
        self.closings = FakeFlowClosingRecorderAdapter()
        worker = WaitingOrdersWorker(
            self.accesses.use_case,
            {HYPERLIQUID: connection_of(self.exchange, self.protection_exchange)},
            self.orders,
            InMemoryProtectionRepositoryAdapter(self.protections, TENANT),
            self.waiting_orders,
            SLIPPAGE,
            self.clock,
            self.exclusion,
        )
        self.use_case = worker.follow_with(FlowOrderFollowers(self.rejected, self.opened, self.closings))

    @property
    def address(self) -> str:
        return self.access.value("account_address")

    def opening(self, coin: str = "BTC", size: Decimal = SIZE) -> WaitingOrder:
        order = LimitOrder(coin, Direction.LONG, size, LIMIT_PRICE)
        return self._waiting(WaitingOrder(ACCOUNT, SOURCE, 2, order, EXPIRES_AT, PROTECTION))

    def closing(self, following: FlowOpening | None = None) -> WaitingOrder:
        """The closing of a long of the whole size, which the account holds with its stop loss on the exchange."""
        self.exchange.hold(self.access, HeldPosition("BTC", Direction.LONG, SIZE, 2, LIMIT_PRICE))
        order = LimitOrder("BTC", Direction.LONG, SIZE, Decimal(90010), reduce_only=True)
        return self._waiting(WaitingOrder(ACCOUNT, SOURCE, 2, order, EXPIRES_AT, following=following))

    def held_with_stop(self, size: Decimal) -> None:
        """A long of the size the flow opened at limit, with the stop loss of its plan on the exchange."""
        self.fill(self.opening(size=size), size)
        self.follow()
        assert (self.position_size(), self.stops()) == (size, [Decimal(81000)])

    def partial_closing(self, size: Decimal) -> WaitingOrder:
        """The closing of a part of the long the account holds, of the size."""
        order = LimitOrder("BTC", Direction.LONG, size, Decimal(90010), reduce_only=True)
        return self._waiting(WaitingOrder(ACCOUNT, SOURCE, 2, order, EXPIRES_AT, closes_part=True))

    def minimum_at(self, value: Decimal) -> None:
        self.exchange.markets["BTC"] = replace(self.exchange.markets["BTC"], min_order_value=value)

    def _waiting(self, order: WaitingOrder) -> WaitingOrder:
        self.waiting_orders.add(order)
        self.exchange.resting[order.id] = order.order
        return order

    def fill(self, order: WaitingOrder, size: Decimal) -> None:
        self.exchange.fill_limit(order.order, size, self.access)

    def expire(self) -> None:
        self.clock.current = EXPIRES_AT

    def follow(self, end: WaitingEnd = WaitingEnd.WHEN_DUE) -> int:
        return self.use_case.execute(FollowWaitingOrdersCommand(account_id=ACCOUNT, end=end))

    def waiting(self) -> list[WaitingOrder]:
        return [order for _, order in self.store.orders]

    def stops(self, coin: str = "BTC") -> list[Decimal]:
        placed = self.protection_exchange.of(self.address, coin)
        return [order.trigger_price for order in placed if order.kind is ProtectionKind.STOP_LOSS]

    def position_size(self, coin: str = "BTC") -> Decimal | None:
        held = self.exchange.positions.get((self.address, coin))
        return None if held is None else held.size

    def recorded(self, order: WaitingOrder) -> Order:
        return self.orders.get(order.id)


@pytest.fixture
def bench() -> Bench:
    return Bench()


def test_an_account_with_nothing_waiting_is_neither_held_nor_opened(bench: Bench) -> None:
    assert bench.follow() == 0

    assert bench.exclusion.held == []
    assert bench.exchange.signers == []


def test_the_account_is_held_while_its_orders_are_followed_and_free_after(bench: Bench) -> None:
    bench.opening()

    assert bench.follow() == 1

    assert bench.exclusion.held == [ACCOUNT]
    assert bench.exclusion.free(ACCOUNT)


def test_an_order_still_waiting_with_nothing_executed_is_left_as_it_is(bench: Bench) -> None:
    order = bench.opening()

    bench.follow()

    assert bench.waiting() == [order]
    assert bench.orders.orders == []
    assert bench.exchange.limit_cancelled == []
    assert bench.stops() == []


def test_an_opening_executed_for_the_whole_is_recorded_with_what_the_exchange_read(bench: Bench) -> None:
    order = bench.opening()
    bench.fill(order, SIZE)

    bench.follow()

    recorded = bench.recorded(order)
    assert recorded.status is OrderStatus.FILLED
    assert recorded.execution is not None
    assert (recorded.execution.average_price, recorded.execution.filled_size, recorded.execution.fee) == (
        LIMIT_PRICE,
        SIZE,
        LIMIT_FEE,
    )
    assert recorded.request.limit_price == LIMIT_PRICE
    assert bench.waiting() == []
    assert bench.exchange.sent == []


def test_an_opening_executed_for_the_whole_gets_the_protection_of_its_plan_and_is_told(bench: Bench) -> None:
    order = bench.opening()
    bench.fill(order, SIZE)

    bench.follow()

    placed = bench.protection_exchange.of(bench.address, "BTC")
    assert {(each.kind, each.trigger_price) for each in placed} == {
        (ProtectionKind.STOP_LOSS, Decimal(81000)),
        (ProtectionKind.TAKE_PROFIT, Decimal(99000)),
    }
    assert bench.opened.told == [("aperta", FLOW, "Alfa", "BTC", "long", 2, SIZE * LIMIT_PRICE)]
    assert bench.opened.shares == [(LIMIT_PRICE, SIZE, Decimal(0))]


def test_the_first_partial_execution_of_an_opening_is_protected_and_remembered(bench: Bench) -> None:
    order = bench.opening()
    bench.fill(order, HALF)

    bench.follow()

    assert bench.stops() == [Decimal(81000)]
    assert bench.waiting() == [order.filled(HALF)]
    assert bench.orders.orders == []
    assert bench.opened.told == []


def test_a_later_execution_keeps_the_protection_that_covers_the_whole_position(bench: Bench) -> None:
    order = bench.opening()
    bench.fill(order, HALF)
    bench.follow()
    bench.fill(order, Decimal("0.0015"))

    bench.follow()

    assert bench.stops() == [Decimal(81000)]
    assert bench.waiting() == [order.filled(Decimal("0.0015"))]
    assert len([each for each in bench.protection_exchange.placed if each.kind is ProtectionKind.STOP_LOSS]) == 1


def test_an_execution_already_remembered_asks_nothing_more_of_the_exchange(bench: Bench) -> None:
    order = bench.opening()
    bench.fill(order, HALF)
    bench.follow()
    placed = len(bench.protection_exchange.placed)

    bench.follow()

    assert len(bench.protection_exchange.placed) == placed
    assert bench.waiting() == [order.filled(HALF)]


def test_at_the_expiry_the_order_is_cancelled_and_what_is_left_goes_to_the_market(bench: Bench) -> None:
    order = bench.opening()
    bench.fill(order, HALF)
    bench.follow()
    bench.expire()

    bench.follow()

    assert bench.exchange.limit_cancelled == [order.id]
    (rest,) = bench.exchange.sent
    assert (rest.coin, rest.direction, rest.size, rest.reduce_only) == ("BTC", Direction.LONG, HALF, False)
    assert rest.id != order.id
    assert bench.waiting() == []
    assert bench.position_size() == SIZE
    assert bench.stops() == [Decimal(81000)]


def test_the_two_parts_of_an_order_concluded_at_its_expiry_are_recorded_each_with_its_outcome(bench: Bench) -> None:
    order = bench.opening()
    bench.fill(order, HALF)
    bench.expire()

    bench.follow()

    at_limit, at_market = bench.recorded(order), bench.orders.orders[0]
    assert at_limit.execution is not None
    assert at_market.execution is not None
    assert (at_limit.execution.filled_size, at_limit.execution.average_price) == (HALF, LIMIT_PRICE)
    assert (at_market.execution.filled_size, at_market.execution.average_price) == (HALF, MARKET_PRICE)
    assert at_market.request.source == SOURCE
    assert at_market.request.limit_price is None


def test_the_notice_of_an_order_concluded_in_two_parts_tells_its_average_price_and_its_shares(bench: Bench) -> None:
    order = bench.opening()
    bench.fill(order, HALF)
    bench.expire()

    bench.follow()

    assert bench.opened.told == [("aperta", FLOW, "Alfa", "BTC", "long", 2, HALF * LIMIT_PRICE + HALF * MARKET_PRICE)]
    assert bench.opened.shares == [(Decimal(90050), HALF, HALF)]


def test_an_order_never_executed_goes_to_the_market_for_the_whole_at_its_expiry(bench: Bench) -> None:
    order = bench.opening()
    bench.expire()

    bench.follow()

    assert bench.exchange.limit_cancelled == [order.id]
    (rest,) = bench.exchange.sent
    assert rest.size == SIZE
    assert bench.recorded(order).status is OrderStatus.CANCELLED
    # Measured on the price the market executed at: the stop of the plan lies beyond the default one from there.
    assert bench.stops() == [Decimal("81090.0")]
    assert bench.opened.shares == [(MARKET_PRICE, Decimal(0), SIZE)]


def test_what_is_left_of_an_opening_below_the_minimum_of_the_exchange_is_not_sent(bench: Bench) -> None:
    order = bench.opening()
    executed = Decimal("0.0019")
    bench.fill(order, executed)
    bench.expire()

    bench.follow()

    assert bench.exchange.limit_cancelled == [order.id]
    assert bench.exchange.sent == []
    assert bench.position_size() == executed
    assert bench.waiting() == []
    assert bench.opened.shares == [(LIMIT_PRICE, executed, Decimal(0))]


def test_an_opening_the_market_refuses_at_its_expiry_is_told_as_refused(bench: Bench) -> None:
    order = bench.opening()
    bench.expire()
    bench.exchange.rejection = "Insufficient margin to place order. asset=0"

    bench.follow()

    assert bench.recorded(order).status is OrderStatus.CANCELLED
    assert bench.waiting() == []
    assert bench.opened.told == []
    assert [told[0] for told in bench.rejected.told] == ["rifiutato"]


def test_an_order_taken_off_the_book_before_its_expiry_is_concluded_with_nothing_sent(bench: Bench) -> None:
    order = bench.opening()
    bench.fill(order, HALF)
    bench.exchange.cancel_limit_order(bench.access, order.order)

    bench.follow()

    assert bench.exchange.sent == []
    assert bench.waiting() == []
    assert bench.opened.shares == [(LIMIT_PRICE, HALF, Decimal(0))]
    assert bench.stops() == [Decimal(81000)]


def test_an_opening_whose_stop_loss_the_exchange_refuses_is_cancelled_and_its_position_closed(bench: Bench) -> None:
    order = bench.opening()
    bench.fill(order, HALF)
    bench.protection_exchange.rejections[ProtectionKind.STOP_LOSS] = REFUSED_STOP

    bench.follow()

    assert bench.exchange.limit_cancelled == [order.id]
    assert bench.position_size() is None
    assert bench.waiting() == []
    (closing,) = bench.closings.closings
    assert (closing.asset, closing.unprotected) == ("BTC", True)


def test_a_closing_executed_for_the_whole_is_recorded_and_leaves_no_protection(bench: Bench) -> None:
    order = bench.closing()
    bench.protection_exchange.place(bench.access, a_stop())
    bench.fill(order, SIZE)

    bench.follow()

    recorded = bench.recorded(order)
    assert recorded.execution is not None
    assert (recorded.execution.average_price, recorded.execution.realized_pnl) == (Decimal(90010), REALIZED_ON_CLOSE)
    (closing,) = bench.closings.closings
    assert (closing.flow_id, closing.cycle, closing.asset, closing.fill) == (FLOW, SENT_AT, "BTC", recorded.execution)
    assert (closing.unprotected, closing.reversing) == (False, False)
    assert closing.shares == (Decimal(90010), SIZE, Decimal(0))
    assert bench.waiting() == []


def test_the_protections_of_a_position_leave_the_exchange_once_its_closing_is_executed(bench: Bench) -> None:
    order = bench.opening()
    bench.fill(order, SIZE)
    bench.follow()
    closing = bench.closing()
    bench.exchange.fill_limit(closing.order, SIZE)

    bench.follow()

    assert bench.protection_exchange.of(bench.address, "BTC") == ()


def test_a_closing_still_waiting_leaves_the_protections_of_its_position(bench: Bench) -> None:
    order = bench.opening()
    bench.fill(order, SIZE)
    bench.follow()
    closing = bench.closing()
    bench.exchange.fill_limit(closing.order, HALF)

    bench.follow()

    assert bench.stops() == [Decimal(81000)]
    assert bench.waiting() == [closing.filled(HALF)]
    assert bench.closings.closings == []


def test_at_the_expiry_of_a_closing_the_market_closes_the_whole_position_left(bench: Bench) -> None:
    order = bench.closing()
    bench.fill(order, Decimal("0.00195"))
    bench.expire()

    bench.follow()

    assert bench.exchange.limit_cancelled == [order.id]
    (rest,) = bench.exchange.sent
    # Worth less than the minimum of the exchange: a closing goes all the same.
    assert (rest.size, rest.reduce_only) == (Decimal("0.00005"), True)
    assert bench.position_size() is None
    (closing,) = bench.closings.closings
    assert closing.fill.filled_size == SIZE
    assert closing.fill.realized_pnl == REALIZED_ON_CLOSE * 2
    assert closing.shares is not None
    assert closing.shares[1:] == (Decimal("0.00195"), Decimal("0.00005"))


# Bug 869, ADR chiusura-parziale-a-limite-seguita-per-la-sola-parte: a closing of a part never closes the position by
# itself, and its rest goes to the market only for what is missing of the part.
HELD = Decimal("0.004")
PART_LEFT = HELD - SIZE


def test_a_closing_of_a_part_executed_on_the_book_leaves_the_position_open_with_its_protections(bench: Bench) -> None:
    bench.held_with_stop(HELD)
    order = bench.partial_closing(SIZE)
    bench.fill(order, SIZE)

    bench.follow()

    assert bench.recorded(order).status is OrderStatus.FILLED
    assert bench.waiting() == []
    assert bench.position_size() == PART_LEFT
    assert bench.stops() == [Decimal(81000)]
    assert bench.closings.closings == []
    assert bench.exchange.sent == []


def test_at_the_expiry_of_a_closing_of_a_part_the_market_takes_only_what_is_missing_of_the_part(bench: Bench) -> None:
    bench.held_with_stop(HELD)
    order = bench.partial_closing(SIZE)
    bench.fill(order, HALF)
    bench.expire()

    bench.follow()

    assert bench.exchange.limit_cancelled == [order.id]
    (rest,) = bench.exchange.sent
    assert (rest.coin, rest.size, rest.reduce_only, rest.is_buy) == ("BTC", HALF, True, False)
    assert bench.orders.get(rest.id).status is OrderStatus.FILLED
    assert bench.position_size() == PART_LEFT
    assert bench.stops() == [Decimal(81000)]
    assert bench.closings.closings == []
    assert bench.waiting() == []


def test_a_closing_of_a_part_concluded_by_a_cycle_sends_the_part_to_the_market(bench: Bench) -> None:
    bench.held_with_stop(HELD)
    bench.partial_closing(SIZE)

    bench.follow(WaitingEnd.AT_MARKET)

    (rest,) = bench.exchange.sent
    assert (rest.size, rest.reduce_only) == (SIZE, True)
    assert bench.position_size() == PART_LEFT
    assert bench.closings.closings == []


def test_the_rest_of_a_part_closes_the_whole_position_when_what_it_leaves_is_below_the_minimum(bench: Bench) -> None:
    bench.held_with_stop(HELD)
    order = bench.partial_closing(SIZE)
    bench.fill(order, HALF)
    # What the rest would leave, 0.002 BTC, is worth 180 USDC; the whole position, 0.003 BTC, 270.
    bench.minimum_at(Decimal(200))
    bench.expire()

    bench.follow()

    (rest,) = bench.exchange.sent
    assert (rest.size, rest.reduce_only) == (HELD - HALF, True)
    assert bench.position_size() is None
    assert bench.protection_exchange.of(bench.address, "BTC") == ()
    (closing,) = bench.closings.closings
    assert closing.shares is not None
    assert closing.shares[1:] == (HALF, HELD - HALF)


def test_the_rest_of_a_part_worth_less_than_the_minimum_is_not_sent(bench: Bench) -> None:
    bench.held_with_stop(HELD)
    order = bench.partial_closing(SIZE)
    bench.fill(order, HALF)
    # What is missing of the part, 0.001 BTC, is worth 90 USDC; what it would leave, 0.002 BTC, 180.
    bench.minimum_at(Decimal(100))
    bench.expire()

    bench.follow()

    assert bench.exchange.limit_cancelled == [order.id]
    assert bench.exchange.sent == []
    assert bench.recorded(order).status is OrderStatus.PARTIALLY_FILLED
    assert bench.position_size() == HELD - HALF
    assert bench.stops() == [Decimal(81000)]
    assert bench.closings.closings == []


def test_a_closing_whose_position_is_gone_is_cancelled_and_concluded_with_nothing_else(bench: Bench) -> None:
    order = bench.closing()
    del bench.exchange.positions[bench.address, "BTC"]

    bench.follow()

    assert bench.exchange.limit_cancelled == [order.id]
    assert bench.exchange.sent == []
    assert bench.recorded(order).status is OrderStatus.CANCELLED
    assert bench.waiting() == []
    assert bench.closings.closings == []


def test_what_a_closing_executed_before_its_position_went_is_recorded_among_the_orders(bench: Bench) -> None:
    order = bench.closing()
    bench.exchange.fill_limit(order.order, HALF)
    del bench.exchange.positions[bench.address, "BTC"]

    bench.follow()

    recorded = bench.recorded(order)
    assert recorded.execution is not None
    assert recorded.execution.filled_size == HALF
    assert bench.closings.closings == []


def a_stop() -> ProtectionOrder:
    return ProtectionOrder("BTC", ProtectionKind.STOP_LOSS, Direction.LONG, Decimal(81000))


def a_reversal() -> FlowOpening:
    return FlowOpening("BTC", Direction.SHORT, Decimal(180), 3, ProtectionRequest(None, None, Decimal(10), None))


def test_the_opening_of_a_reversal_goes_at_limit_until_the_expiry_of_its_closing(bench: Bench) -> None:
    order = bench.closing(a_reversal())
    bench.exchange.depths["BTC"] = BOOK
    bench.fill(order, SIZE)

    bench.follow()

    (closing,) = bench.closings.closings
    assert closing.reversing
    (opening,) = bench.waiting()
    assert (opening.order.direction, opening.order.price, opening.order.reduce_only) == (
        Direction.SHORT,
        Decimal(90010),
        False,
    )
    assert (opening.expires_at, opening.leverage, opening.flow_id) == (EXPIRES_AT, 3, FLOW)
    assert bench.exchange.sent == []


def test_the_opening_of_a_reversal_goes_to_the_market_when_its_closing_ends_at_the_expiry(bench: Bench) -> None:
    order = bench.closing(a_reversal())
    bench.fill(order, HALF)
    bench.expire()

    bench.follow()

    rest, opening = bench.exchange.sent
    assert (rest.reduce_only, rest.size) == (True, HALF)
    assert (opening.reduce_only, opening.direction) == (False, Direction.SHORT)
    assert bench.waiting() == []
    assert [told[4] for told in bench.opened.told] == ["short"]
    assert bench.stops() == [MARKET_PRICE * Decimal("1.1")]


def test_the_opening_of_a_reversal_is_not_sent_when_its_closing_is_cancelled(bench: Bench) -> None:
    order = bench.closing(a_reversal())
    bench.fill(order, SIZE)

    bench.follow(WaitingEnd.CANCELLED)

    assert bench.waiting() == []
    assert bench.exchange.sent == []
    assert len(bench.closings.closings) == 1


def test_the_opening_of_a_reversal_is_not_sent_when_the_position_was_closed_by_something_else(bench: Bench) -> None:
    order = bench.closing(a_reversal())
    del bench.exchange.positions[bench.address, "BTC"]

    bench.follow()

    assert bench.exchange.limit_cancelled == [order.id]
    assert bench.waiting() == []
    assert bench.exchange.sent == []


def test_a_run_asked_to_conclude_sends_the_rest_to_the_market_before_the_expiry(bench: Bench) -> None:
    order = bench.opening()
    bench.fill(order, HALF)

    bench.follow(WaitingEnd.AT_MARKET)

    assert bench.exchange.limit_cancelled == [order.id]
    assert [rest.size for rest in bench.exchange.sent] == [HALF]
    assert bench.waiting() == []


def test_a_run_asked_to_cancel_sends_nothing_to_the_market_and_keeps_what_was_executed(bench: Bench) -> None:
    order = bench.opening()
    bench.fill(order, HALF)
    bench.expire()

    bench.follow(WaitingEnd.CANCELLED)

    assert bench.exchange.limit_cancelled == [order.id]
    assert bench.exchange.sent == []
    assert bench.waiting() == []
    assert bench.position_size() == HALF
    assert bench.stops() == [Decimal(81000)]
    assert bench.opened.shares == [(LIMIT_PRICE, HALF, Decimal(0))]


def test_a_closing_cancelled_in_part_is_recorded_among_the_orders_and_not_in_the_history(bench: Bench) -> None:
    order = bench.closing()
    bench.fill(order, HALF)

    bench.follow(WaitingEnd.CANCELLED)

    assert bench.recorded(order).status is OrderStatus.PARTIALLY_FILLED
    assert bench.closings.closings == []
    assert bench.position_size() == HALF


def test_the_orders_of_a_flow_are_found_whatever_account_they_wait_on(bench: Bench) -> None:
    order = bench.opening()

    followed = bench.use_case.execute(FollowWaitingOrdersCommand(flow_id=FLOW, end=WaitingEnd.CANCELLED))

    assert followed == 1
    assert bench.exchange.limit_cancelled == [order.id]
    assert bench.use_case.execute(FollowWaitingOrdersCommand(flow_id=uuid4(), end=WaitingEnd.CANCELLED)) == 0


def test_a_run_on_one_asset_leaves_the_orders_of_the_others(bench: Bench) -> None:
    btc, eth = bench.opening(), bench.opening("ETH")

    bench.use_case.execute(FollowWaitingOrdersCommand(account_id=ACCOUNT, asset="ETH", end=WaitingEnd.CANCELLED))

    assert bench.exchange.limit_cancelled == [eth.id]
    assert bench.waiting() == [btc]


def test_a_command_that_names_neither_an_account_nor_a_flow_follows_nothing(bench: Bench) -> None:
    bench.opening()

    assert bench.use_case.execute(FollowWaitingOrdersCommand()) == 0


def test_between_the_cycles_an_error_on_one_order_leaves_the_others_going(bench: Bench) -> None:
    closing, opening = bench.closing(), bench.opening("ETH")
    bench.exchange.fill_limit(opening.order, SIZE)
    bench.exchange.unreached_readings = 1

    bench.follow()

    assert bench.waiting() == [closing]
    assert bench.recorded(opening).status is OrderStatus.FILLED


def test_between_the_cycles_a_temporary_error_is_not_tried_again(bench: Bench) -> None:
    order = bench.opening()
    bench.expire()
    bench.exchange.reachable = False

    bench.follow()

    assert bench.waiting() == [order]
    assert bench.orders.orders == []


def test_a_run_asked_to_conclude_fails_when_the_exchange_does_not_answer(bench: Bench) -> None:
    order = bench.opening()
    bench.exchange.reachable = False

    with pytest.raises(OrderExchangeUnavailableError):
        bench.follow(WaitingEnd.AT_MARKET)

    assert bench.waiting() == [order]
    assert bench.exclusion.free(ACCOUNT)


def test_an_order_of_a_flow_the_tenant_no_longer_has_is_concluded_without_a_notice(bench: Bench) -> None:
    bench.store.flow_name_of = lambda _flow_id: None
    order = bench.opening()
    bench.fill(order, SIZE)

    bench.follow()

    assert bench.recorded(order).status is OrderStatus.FILLED
    assert bench.opened.told == []
