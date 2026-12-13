from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.simulation.simulated_limit_order import SimulatedLimitOrder
from autotrading.domain.orders.simulation.simulated_position import SimulatedPosition
from autotrading.domain.orders.traded_range import TradedRange, TradedSpan

SENT_AT = datetime(2026, 12, 11, 12, 0, 20, tzinfo=UTC)
NEXT_MINUTE = datetime(2026, 12, 11, 12, 1, tzinfo=UTC)
MINUTE = timedelta(minutes=1)
BUY = LimitOrder("BTC", Direction.LONG, Decimal("0.002"), Decimal(90000))
CLOSING = LimitOrder("BTC", Direction.LONG, Decimal("0.002"), Decimal(90010), reduce_only=True)


def waiting(order: LimitOrder = BUY, leverage: int = 2) -> SimulatedLimitOrder:
    return SimulatedLimitOrder(order, leverage, Decimal("0.00015"), 40, SENT_AT, SENT_AT)


def traded(starts_at: datetime, low: str, high: str) -> TradedRange:
    return TradedRange((TradedSpan(starts_at, Decimal(low), Decimal(high)),), starts_at + MINUTE)


def a_position(direction: Direction) -> SimulatedPosition:
    return SimulatedPosition(
        "BTC", direction, Decimal("0.002"), 2, Decimal(90000), Decimal(90), Decimal("0.0125"), funded_until=SENT_AT
    )


def test_an_opening_commits_the_margin_of_its_value_at_its_leverage() -> None:
    assert waiting(leverage=2).committed_margin == Decimal(90)
    assert (waiting().id, waiting().coin) == (BUY.id, "BTC")


def test_an_order_that_only_reduces_a_position_commits_no_margin() -> None:
    assert waiting(CLOSING).committed_margin == 0


def test_a_trade_beyond_the_price_in_a_whole_minute_after_the_sending_reaches_the_order() -> None:
    assert waiting().reached_by(traded(NEXT_MINUTE, "89990", "90005"))
    assert not waiting().reached_by(traded(NEXT_MINUTE, "90000", "90005"))


def test_the_minute_the_order_was_sent_in_never_reaches_it() -> None:
    assert not waiting().reached_by(traded(NEXT_MINUTE - MINUTE, "89000", "90005"))


def test_a_sell_is_reached_by_a_trade_above_its_price() -> None:
    assert waiting(CLOSING).reached_by(traded(NEXT_MINUTE, "90000", "90020"))
    assert not waiting(CLOSING).reached_by(traded(NEXT_MINUTE, "89000", "90010"))


def test_the_trades_are_looked_at_up_to_where_their_reading_is_complete_never_back() -> None:
    watched = waiting().watched(traded(NEXT_MINUTE, "90000", "90005"))

    assert watched.watched_until == NEXT_MINUTE + MINUTE
    assert watched.placed_at == SENT_AT
    assert watched.watched(TradedRange((), NEXT_MINUTE)) == watched
    assert not watched.reached_by(traded(NEXT_MINUTE, "89000", "90005"))


def test_an_order_that_only_reduces_has_nothing_to_reduce_without_its_position() -> None:
    assert waiting(CLOSING).has_nothing_to_reduce(None)
    assert waiting(CLOSING).has_nothing_to_reduce(a_position(Direction.SHORT))
    assert not waiting(CLOSING).has_nothing_to_reduce(a_position(Direction.LONG))


def test_an_opening_never_depends_on_a_position() -> None:
    assert not waiting().has_nothing_to_reduce(None)
    assert not replace(waiting(), leverage=5).has_nothing_to_reduce(a_position(Direction.SHORT))
