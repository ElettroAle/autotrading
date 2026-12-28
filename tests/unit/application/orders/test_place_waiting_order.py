"""An opening or a closing of the agent put on the book at limit and remembered as a waiting order (R1.5.6, ADR
ordine-a-limite-in-attesa-registrato-dalla-piattaforma).
"""

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from autotrading.application.orders.errors import OrderExchangeUnavailableError
from autotrading.application.orders.place_waiting_order import PlaceWaitingOrderCommand, PlaceWaitingOrderUseCase
from autotrading.application.orders.sending import RetriedCalls
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.errors import LeverageAboveMaximumError, NoLimitPriceError
from autotrading.domain.orders.flow_link import FlowLink
from autotrading.domain.orders.flow_order import FlowOpening
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.limit_order import LimitPlacement
from autotrading.domain.orders.margin_mode import MarginMode
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.market_depth import DepthLevel, MarketDepth
from autotrading.domain.orders.order import Order, OrderOrigin, OrderSource, OrderStatus
from autotrading.domain.orders.protection_request import ProtectionRequest
from autotrading.domain.orders.rejection import RejectionReason
from autotrading.domain.orders.slippage import Slippage
from autotrading.domain.orders.waiting_order import WaitingOrder
from tests.fakes.cycles import FakeClockAdapter
from tests.fakes.order_exchange import FakeOrderExchangeAdapter
from tests.fakes.order_repository import InMemoryOrderRepositoryAdapter
from tests.fakes.pause import FakePauseAdapter
from tests.fakes.trading_access import TENANT
from tests.fakes.waiting_orders import InMemoryWaitingOrderRepositoryAdapter, WaitingOrderStore
from tests.support.exchange_connections import connection_of
from tests.support.retries import unlimited_retry
from tests.support.trading import HYPERLIQUID, new_access

SENT_AT = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
SLIPPAGE = Slippage.percent(Decimal(2))
ACCESS = new_access()
ACCOUNT_ID = uuid4()
SOURCE = OrderSource(OrderOrigin.FLOW, flow=FlowLink(uuid4(), SENT_AT, "BTC"))
PROTECTION = ProtectionRequest(None, None, Decimal(10), None)
BOOK = MarketDepth(bids=(DepthLevel(Decimal(90000), Decimal(2)),), asks=(DepthLevel(Decimal(90010), Decimal(2)),))
MOVED = MarketDepth(bids=(DepthLevel(Decimal(88000), Decimal(2)),), asks=(DepthLevel(Decimal(88010), Decimal(2)),))
CROSSED = "Post only order would have immediately matched, bbo was 88000@88010. asset=0"
LONG = LimitPlacement.opening("BTC", Direction.LONG, Decimal(200))


class Bench:
    def __init__(self) -> None:
        self.exchange = FakeOrderExchangeAdapter()
        self.exchange.depths["BTC"] = BOOK
        self.store = WaitingOrderStore()
        self.orders = InMemoryOrderRepositoryAdapter()
        self.waits = FakePauseAdapter()
        self.calls = RetriedCalls(unlimited_retry(self.waits))
        self.use_case = PlaceWaitingOrderUseCase(
            {HYPERLIQUID: connection_of(self.exchange)},
            InMemoryWaitingOrderRepositoryAdapter(self.store, TENANT),
            self.orders,
            SLIPPAGE,
            FakeClockAdapter(SENT_AT),
        )

    def command(self, placement: LimitPlacement = LONG, leverage: int = 2) -> PlaceWaitingOrderCommand:
        protection = None if placement.reduce_only else PROTECTION
        return PlaceWaitingOrderCommand(
            ACCESS, ACCOUNT_ID, SOURCE, leverage, placement, 240, protection, self.calls, self.book_of(placement.coin)
        )

    def book_of(self, coin: str) -> Callable[[], Market]:
        """As who sends the order reads it: the market with its order book, retried with the other calls."""
        return lambda: self.calls.run(coin, lambda: self.exchange.order_market(coin))

    def waiting(self) -> list[WaitingOrder]:
        return [order for _, order in self.store.orders]


@pytest.fixture
def bench() -> Bench:
    return Bench()


def test_an_opening_is_put_on_the_book_at_the_best_price_of_its_side_and_remembered(bench: Bench) -> None:
    placed = bench.use_case.execute(bench.command())

    (sent,) = bench.exchange.limit_sent
    assert isinstance(placed, WaitingOrder)
    assert (sent.coin, sent.price, sent.size, sent.is_buy, sent.reduce_only) == (
        "BTC",
        Decimal(90000),
        Decimal("0.00222"),
        True,
        False,
    )
    assert placed.order == sent
    assert bench.waiting() == [placed]
    assert bench.exchange.sent == []
    assert bench.orders.orders == []


def test_the_order_goes_to_the_exchange_with_the_market_it_was_priced_on(bench: Bench) -> None:
    # ADR ordini-a-limite-del-simulato-eseguiti-sugli-scambi-reali: the exchange gets the book the price came from.
    bench.use_case.execute(bench.command())

    (market,) = bench.exchange.limit_priced_on
    assert market.depth == BOOK


def test_the_waiting_order_keeps_who_sent_it_its_leverage_its_protection_and_its_expiry(bench: Bench) -> None:
    placed = bench.use_case.execute(bench.command())

    assert isinstance(placed, WaitingOrder)
    assert (placed.account_id, placed.source, placed.leverage, placed.protection) == (ACCOUNT_ID, SOURCE, 2, PROTECTION)
    assert placed.expires_at == SENT_AT + timedelta(minutes=240)
    assert placed.filled_size == Decimal(0)


def test_the_leverage_of_an_opening_is_set_with_isolated_margin_before_the_order_goes(bench: Bench) -> None:
    bench.use_case.execute(bench.command(leverage=3))

    key = (ACCESS.value("account_address"), "BTC")
    assert (bench.exchange.leverages[key], bench.exchange.margins[key]) == (3, MarginMode.ISOLATED)


def test_a_leverage_above_the_maximum_of_the_market_sends_nothing(bench: Bench) -> None:
    with pytest.raises(LeverageAboveMaximumError):
        bench.use_case.execute(bench.command(leverage=41))

    assert bench.exchange.limit_sent == []
    assert bench.waiting() == []


def test_a_leverage_the_exchange_refuses_is_recorded_as_the_outcome_of_the_order(bench: Bench) -> None:
    bench.exchange.leverage_rejection = "Cannot set leverage"

    placed = bench.use_case.execute(bench.command())

    assert isinstance(placed, Order)
    assert placed.status is OrderStatus.REJECTED
    assert placed.request.limit_price == Decimal(90000)
    assert bench.orders.orders == [placed]
    assert bench.exchange.limit_sent == []
    assert bench.waiting() == []


def test_a_closing_waits_for_the_whole_position_and_leaves_its_leverage_alone(bench: Bench) -> None:
    held = HeldPosition("BTC", Direction.LONG, Decimal("0.5"), 4, Decimal(80000))

    placed = bench.use_case.execute(bench.command(LimitPlacement.closing(held), leverage=4))

    assert isinstance(placed, WaitingOrder)
    assert (placed.order.price, placed.order.size, placed.order.reduce_only) == (Decimal(90010), Decimal("0.5"), True)
    assert (placed.leverage, placed.protection, placed.is_opening, placed.closes_part) == (4, None, False, False)
    assert bench.exchange.leverages == {}


def test_a_closing_of_a_part_is_remembered_as_closing_a_part(bench: Bench) -> None:
    """Bug 869, ADR chiusura-parziale-a-limite-seguita-per-la-sola-parte: its rest closes only the part."""
    held = HeldPosition("BTC", Direction.LONG, Decimal("0.5"), 4, Decimal(80000))

    placed = bench.use_case.execute(bench.command(LimitPlacement.closing(held, Decimal("0.2")), leverage=4))

    assert isinstance(placed, WaitingOrder)
    assert (placed.order.size, placed.closes_part) == (Decimal("0.2"), True)
    assert bench.waiting() == [placed]


def test_an_order_refused_because_it_would_cross_the_book_is_put_back_once_at_the_price_read_again(
    bench: Bench,
) -> None:
    bench.exchange.limit_rejections = [CROSSED]
    bench.exchange.moved_depths["BTC"] = [MOVED]

    placed = bench.use_case.execute(bench.command())

    first, second = bench.exchange.limit_sent
    assert isinstance(placed, WaitingOrder)
    assert (first.price, second.price) == (Decimal(90000), Decimal(88000))
    assert [market.depth for market in bench.exchange.limit_priced_on] == [BOOK, MOVED]
    assert second.size == Decimal("0.00227")
    assert first.id != second.id
    assert placed.order == second
    assert bench.waiting() == [placed]
    assert bench.orders.orders == []


def test_a_second_refusal_is_recorded_as_the_outcome_of_the_order_without_an_order_at_the_market(
    bench: Bench,
) -> None:
    bench.exchange.limit_rejections = [CROSSED, CROSSED]

    placed = bench.use_case.execute(bench.command())

    assert isinstance(placed, Order)
    assert placed.status is OrderStatus.REJECTED
    assert placed.rejection is not None
    assert (placed.rejection.reason, placed.rejection.exchange_message) == (RejectionReason.WOULD_CROSS_BOOK, CROSSED)
    assert placed.id == bench.exchange.limit_sent[1].id
    assert len(bench.exchange.limit_sent) == 2
    assert bench.orders.orders == [placed]
    assert bench.exchange.sent == []
    assert bench.waiting() == []


def test_any_other_refusal_is_the_outcome_at_once(bench: Bench) -> None:
    bench.exchange.limit_rejections = ["Insufficient margin to place order. asset=0"]

    placed = bench.use_case.execute(bench.command())

    assert isinstance(placed, Order)
    assert placed.rejection is not None
    assert placed.rejection.reason is RejectionReason.INSUFFICIENT_MARGIN
    assert len(bench.exchange.limit_sent) == 1
    assert bench.waiting() == []


def test_the_order_is_known_to_the_platform_before_it_reaches_the_exchange(bench: Bench) -> None:
    bench.exchange.unreached_sendings = 99

    with pytest.raises(OrderExchangeUnavailableError):
        bench.use_case.execute(bench.command())

    (kept,) = bench.waiting()
    assert kept.order == bench.exchange.limit_sent[-1]


def test_a_sending_that_failed_goes_again_with_the_same_identifier_when_the_exchange_does_not_know_it(
    bench: Bench,
) -> None:
    bench.exchange.unreached_sendings = 1

    placed = bench.use_case.execute(bench.command())

    first, second = bench.exchange.limit_sent
    assert isinstance(placed, WaitingOrder)
    assert first.id == second.id == placed.id
    assert [attempt.asset for attempt in bench.calls.failed] == ["BTC"]
    assert bench.waiting() == [placed]


def test_an_order_the_exchange_already_has_after_a_lost_answer_is_not_sent_again(bench: Bench) -> None:
    bench.exchange.lost_answers = 1

    placed = bench.use_case.execute(bench.command())

    assert isinstance(placed, WaitingOrder)
    assert len(bench.exchange.limit_sent) == 1
    assert bench.exchange.lookups == [placed.id]


def test_a_book_without_a_price_on_the_side_of_the_order_sends_nothing(bench: Bench) -> None:
    bench.exchange.depths["BTC"] = replace(BOOK, bids=())

    with pytest.raises(NoLimitPriceError):
        bench.use_case.execute(bench.command())

    assert bench.exchange.limit_sent == []


def a_waiting_closing(bench: Bench) -> WaitingOrder:
    """The closing of a long the flow has waiting on the book."""
    bench.exchange.hold(ACCESS, HeldPosition("BTC", Direction.LONG, Decimal("0.002"), 2, Decimal(90000)))
    held = bench.exchange.positions[ACCESS.value("account_address"), "BTC"]
    closing = bench.use_case.execute(bench.command(LimitPlacement.closing(held)))
    assert isinstance(closing, WaitingOrder)
    return closing


SHORT = LimitPlacement.opening("BTC", Direction.SHORT, Decimal(180))


def test_the_opening_of_a_reversal_is_handed_to_the_closing_still_waiting_and_not_sent(bench: Bench) -> None:
    """ADR-ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti: the closing carries the opening to do after."""
    closing = a_waiting_closing(bench)

    carried = bench.use_case.execute(bench.command(SHORT, leverage=3))

    following = FlowOpening("BTC", Direction.SHORT, Decimal(180), 3, PROTECTION)
    assert carried == closing.followed_by(following)
    assert bench.waiting() == [closing.followed_by(following)]
    assert bench.exchange.limit_sent == [closing.order]


def test_an_opening_on_another_asset_is_sent_whatever_closing_waits(bench: Bench) -> None:
    closing = a_waiting_closing(bench)
    bench.exchange.depths["ETH"] = BOOK

    placed = bench.use_case.execute(bench.command(LimitPlacement.opening("ETH", Direction.LONG, Decimal(200))))

    assert isinstance(placed, WaitingOrder)
    assert bench.waiting() == [closing, placed]


def test_the_opening_of_a_reversal_is_never_handed_to_a_closing_of_a_part(bench: Bench) -> None:
    """ADR-chiusura-parziale-a-limite-seguita-per-la-sola-parte: a reversal never uses a closing of a part."""
    bench.exchange.hold(ACCESS, HeldPosition("BTC", Direction.LONG, Decimal("0.002"), 2, Decimal(90000)))
    held = bench.exchange.positions[ACCESS.value("account_address"), "BTC"]
    closing = bench.use_case.execute(bench.command(LimitPlacement.closing(held, Decimal("0.001"))))

    placed = bench.use_case.execute(bench.command(SHORT, leverage=3))

    assert isinstance(placed, WaitingOrder)
    assert placed.is_opening
    assert bench.waiting() == [closing, placed]


def test_an_opening_of_another_flow_is_sent_whatever_closing_waits(bench: Bench) -> None:
    closing = a_waiting_closing(bench)
    other = OrderSource(OrderOrigin.FLOW, flow=FlowLink(uuid4(), SENT_AT, "BTC"))

    placed = bench.use_case.execute(replace(bench.command(SHORT), source=other))

    assert isinstance(placed, WaitingOrder)
    assert bench.waiting() == [closing, placed]


def test_an_order_that_follows_another_shares_the_end_of_its_wait(bench: Bench) -> None:
    expires_at = SENT_AT + timedelta(minutes=17)

    placed = bench.use_case.execute(replace(bench.command(), expires_at=expires_at))

    assert isinstance(placed, WaitingOrder)
    assert placed.expires_at == expires_at


def test_only_an_opening_with_its_protection_is_an_opening_to_carry(bench: Bench) -> None:
    held = HeldPosition("BTC", Direction.LONG, Decimal("0.002"), 2, Decimal(90000))

    assert bench.command().opening == FlowOpening("BTC", Direction.LONG, Decimal(200), 2, PROTECTION)
    assert bench.command(LimitPlacement.closing(held)).opening is None
