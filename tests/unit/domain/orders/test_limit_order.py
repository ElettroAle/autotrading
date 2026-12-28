from decimal import Decimal

import pytest

from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.errors import NoLimitPriceError
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.limit_order import LimitOrder, LimitPlacement
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.market_depth import DepthLevel, MarketDepth

BOOK = MarketDepth(
    bids=(DepthLevel(Decimal(90000), Decimal(1)), DepthLevel(Decimal(89990), Decimal(2))),
    asks=(DepthLevel(Decimal(90010), Decimal(1)), DepthLevel(Decimal(90020), Decimal(2))),
)


def market(depth: MarketDepth | None = BOOK) -> Market:
    return Market("BTC", 40, 5, Decimal(90005), Decimal(10), depth=depth)


@pytest.mark.parametrize(
    ("direction", "reduce_only", "is_buy"),
    [
        (Direction.LONG, False, True),
        (Direction.SHORT, False, False),
        (Direction.LONG, True, False),
        (Direction.SHORT, True, True),
    ],
)
def test_the_side_follows_direction_and_purpose(direction: Direction, reduce_only: bool, is_buy: bool) -> None:
    order = LimitOrder("BTC", direction, Decimal(1), Decimal(90000), reduce_only=reduce_only)

    assert order.is_buy is is_buy


def test_every_limit_order_has_its_own_identifier() -> None:
    first = LimitOrder("BTC", Direction.LONG, Decimal(1), Decimal(90000))
    second = LimitOrder("BTC", Direction.LONG, Decimal(1), Decimal(90000))

    assert first.id != second.id


def test_the_value_of_a_limit_order_is_its_size_at_its_price() -> None:
    assert LimitOrder("BTC", Direction.LONG, Decimal("0.002"), Decimal(90000)).value == Decimal(180)


def test_a_long_opening_waits_at_the_best_bid_with_the_size_of_its_value_at_that_price() -> None:
    order = LimitPlacement.opening("BTC", Direction.LONG, Decimal(200)).order_on(market())

    assert (order.price, order.size, order.reduce_only) == (Decimal(90000), Decimal("0.00222"), False)


def test_a_short_opening_waits_at_the_best_ask() -> None:
    order = LimitPlacement.opening("BTC", Direction.SHORT, Decimal(200)).order_on(market())

    assert (order.price, order.is_buy) == (Decimal(90010), False)


def test_the_closing_of_a_long_sells_the_whole_position_at_the_best_ask_and_only_reduces_it() -> None:
    held = HeldPosition("BTC", Direction.LONG, Decimal("0.5"), 3, Decimal(80000))

    order = LimitPlacement.closing(held).order_on(market())

    assert (order.price, order.size, order.reduce_only, order.is_buy) == (Decimal(90010), Decimal("0.5"), True, False)


def test_the_closing_of_the_whole_position_does_not_close_a_part() -> None:
    held = HeldPosition("BTC", Direction.LONG, Decimal("0.5"), 3, Decimal(80000))

    assert not LimitPlacement.closing(held).closes_part
    assert not LimitPlacement.closing(held, Decimal("0.5")).closes_part


def test_the_closing_of_a_smaller_size_closes_a_part_of_the_position() -> None:
    held = HeldPosition("BTC", Direction.LONG, Decimal("0.5"), 3, Decimal(80000))

    placement = LimitPlacement.closing(held, Decimal("0.2"))

    assert (placement.amount, placement.closes_part) == (Decimal("0.2"), True)


def test_an_opening_closes_no_part() -> None:
    assert not LimitPlacement.opening("BTC", Direction.LONG, Decimal(200)).closes_part


def test_the_closing_of_a_short_buys_at_the_best_bid() -> None:
    held = HeldPosition("BTC", Direction.SHORT, Decimal("0.5"), 3, Decimal(80000))

    order = LimitPlacement.closing(held).order_on(market())

    assert (order.price, order.is_buy) == (Decimal(90000), True)


def test_the_price_is_rounded_to_what_the_market_admits() -> None:
    book = MarketDepth(bids=(DepthLevel(Decimal("90000.126"), Decimal(1)),), asks=())
    rules = Market("BTC", 40, 5, Decimal(90005), Decimal(10), price_decimals=1, depth=book)

    assert rules.limit_price(is_buy=True) == Decimal("90000.1")


@pytest.mark.parametrize("depth", [None, MarketDepth(bids=(), asks=BOOK.asks)])
def test_a_market_without_a_price_on_the_side_of_the_order_gives_no_limit_price(depth: MarketDepth | None) -> None:
    with pytest.raises(NoLimitPriceError) as raised:
        market(depth).limit_price(is_buy=True)

    assert raised.value.coin == "BTC"
