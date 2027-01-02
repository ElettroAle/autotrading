"""The account of a trial (R4.2.3, ADR candele-orarie-e-funding-scaricati-una-volta-per-la-prova)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.errors import OrderBelowMinimumValueError
from autotrading.domain.orders.funding_rate import HourlyFundingRate
from autotrading.domain.orders.limit_order import LimitPlacement
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.protection_request import ProtectionRequest
from autotrading.domain.orders.simulation.replay_account import CandlePrices, ReplayAccount, ReplayCause, with_past_book
from autotrading.domain.orders.slippage import Slippage

AT = datetime(2026, 10, 1, 10, 0, tzinfo=UTC)
HOUR = timedelta(hours=1)
CAPITAL = Decimal(1000)
FEE_RATE = Decimal("0.00045")


def plain(price: str = "60000") -> Market:
    return Market("BTC", 50, 5, Decimal(price), Decimal(10), 5, 1, FEE_RATE, maker_fee_rate=Decimal("0.00015"))


def market(price: str = "60000") -> Market:
    return with_past_book(plain(price))


def protection(stop: str | None = "59000", target: str | None = "61000") -> ProtectionRequest:
    return ProtectionRequest(
        None if stop is None else Decimal(stop), None if target is None else Decimal(target), Decimal(25), None
    )


def account() -> ReplayAccount:
    return ReplayAccount(CAPITAL, Slippage.percent(Decimal("0.1")))


def opened(direction: Direction = Direction.LONG, levels: ProtectionRequest | None = None) -> ReplayAccount:
    replay = account()
    replay.open(plain(), direction, Decimal(600), 2, levels or protection(), AT)
    return replay


def candle(price: str = "60000", *, high: str | None = None, low: str | None = None, at: datetime = AT) -> CandlePrices:
    opening = Decimal(price)
    return CandlePrices(
        at, opening, opening if high is None else Decimal(high), opening if low is None else Decimal(low), opening
    )


def test_the_past_book_leaves_an_order_at_limit_off_the_price_on_its_side() -> None:
    order = LimitPlacement.opening("BTC", Direction.LONG, Decimal(600)).order_on(market())
    assert order.price == Decimal(59994)


def test_a_long_of_a_hundredth_opens_at_the_price_moved_by_the_slippage_and_pays_the_fee() -> None:
    replay = account()
    fill = replay.open(plain(), Direction.LONG, Decimal(600), 2, protection(), AT)
    assert (fill.size, fill.price) == (Decimal("0.01"), Decimal(60060))
    assert fill.fee == Decimal("600.60") * FEE_RATE
    assert replay.account.balance == CAPITAL - fill.fee
    assert (replay.fees, replay.realized_pnl) == (fill.fee, Decimal(0))
    assert replay.protection_levels("BTC") == (Decimal(59000), Decimal(61000))


def test_an_order_under_the_minimum_of_the_exchange_is_refused_and_opens_nothing() -> None:
    replay = account()
    with pytest.raises(OrderBelowMinimumValueError):
        replay.open(plain(), Direction.LONG, Decimal(5), 1, protection(), AT)
    assert replay.position("BTC") is None


def test_a_low_of_58900_closes_at_the_stop_less_the_slippage() -> None:
    replay = opened()
    replay.settle(plain(), candle(low="58900"), HOUR)
    [closing] = replay.closings
    assert (closing.cause, closing.exit_price, closing.closed_at) == (ReplayCause.STOP_LOSS, Decimal(58941), AT + HOUR)
    assert replay.position("BTC") is None
    assert replay.protection_levels("BTC") == (None, None)


def test_stop_and_take_profit_in_the_same_candle_count_as_the_stop_loss() -> None:
    replay = opened()
    replay.settle(plain(), candle(low="58900", high="61100"), HOUR)
    assert [closing.cause for closing in replay.closings] == [ReplayCause.STOP_LOSS]


def test_a_high_beyond_the_target_takes_the_profit() -> None:
    replay = opened()
    replay.settle(plain(), candle(high="61100"), HOUR)
    [closing] = replay.closings
    assert (closing.cause, closing.exit_price) == (ReplayCause.TAKE_PROFIT, Decimal(60939))


def test_a_candle_that_opens_beyond_the_stop_closes_at_its_open() -> None:
    replay = opened()
    replay.settle(plain(), candle("58000"), HOUR)
    [closing] = replay.closings
    assert closing.exit_price == Decimal(57942)


def test_a_short_stops_on_the_high() -> None:
    replay = opened(Direction.SHORT, protection("61000", "59000"))
    replay.settle(plain(), candle(low="58900", high="61100"), HOUR)
    assert [closing.cause for closing in replay.closings] == [ReplayCause.STOP_LOSS]


def test_a_position_with_no_protection_near_is_liquidated_when_the_price_falls_far_enough() -> None:
    replay = opened(levels=ProtectionRequest(None, None, Decimal(90), None))
    replay.settle(plain(), candle(low="20000"), HOUR)
    assert [closing.cause for closing in replay.closings] == [ReplayCause.LIQUIDATION]


def test_the_position_pays_the_funding_of_each_hour() -> None:
    replay = opened()
    balance = replay.account.balance
    rates = [HourlyFundingRate(AT + HOUR, Decimal("0.0001")), HourlyFundingRate(AT + 2 * HOUR, Decimal("0.0001"))]
    replay.pay_funding(plain(), rates)
    assert replay.funding == Decimal("-0.12")
    assert replay.account.balance == balance + replay.funding
    assert replay.realized_pnl == Decimal(0)


def test_a_partial_close_keeps_the_position_and_a_whole_one_records_its_result() -> None:
    replay = opened()
    part = replay.close(plain("60500"), Decimal("0.5"), AT + HOUR)
    assert part is not None
    assert replay.position("BTC") is not None
    replay.close(plain("60500"), Decimal(1), AT + 2 * HOUR, "uscito")
    [closing] = replay.closings
    assert (closing.cause, closing.tag, closing.position.margin) == (ReplayCause.ORDER, "uscito", Decimal("300.30"))
    assert closing.position.realized_pnl == replay.realized_pnl
    assert replay.close(plain(), Decimal(1), AT) is None


def test_an_order_the_other_way_turns_the_position_into_a_new_one() -> None:
    replay = opened()
    replay.open(plain(), Direction.SHORT, Decimal(1200), 2, protection("61000", "59000"), AT + HOUR)
    assert [closing.position.direction for closing in replay.closings] == [Direction.LONG]
    position = replay.position("BTC")
    assert position is not None
    assert position.direction is Direction.SHORT


def test_protections_replaced_and_a_stop_moved() -> None:
    replay = opened()
    replay.protect(plain(), Direction.LONG, protection("58000", None))
    assert replay.protection_levels("BTC") == (Decimal(58000), None)
    replay.move_stop(plain(), Decimal(59500))
    assert replay.protection_levels("BTC") == (Decimal(59500), None)


def test_without_a_position_protections_and_stops_do_nothing() -> None:
    replay = account()
    replay.protect(plain(), Direction.LONG, protection())
    replay.move_stop(plain(), Decimal(59500))
    replay.settle(plain(), candle(), HOUR)
    assert replay.protection_levels("BTC") == (None, None)


def _waiting(wait: timedelta = HOUR * 2) -> ReplayAccount:
    replay = account()
    order = LimitPlacement.opening("BTC", Direction.LONG, Decimal(600)).order_on(market())
    replay.wait_at_limit(market(), order, 2, AT, wait, protection())
    return replay


def test_an_order_at_limit_executes_when_a_candle_goes_beyond_its_price_and_is_protected() -> None:
    replay = _waiting()
    replay.settle(plain(), candle(low="59980", high="61100"), HOUR)
    position = replay.position("BTC")
    assert position is not None
    # Filled inside the candle: its high is not surely after the fill, so no profit is taken on it.
    assert (position.entry_price, replay.closings) == (Decimal(59994), ())
    assert replay.protection_levels("BTC") == (Decimal(59000), Decimal(61000))


def test_an_order_at_limit_not_reached_goes_to_the_market_when_its_wait_ends() -> None:
    replay = _waiting(HOUR)
    replay.settle(plain(), candle("60100"), HOUR)
    assert replay.position("BTC") is None
    replay.settle(plain(), candle("60200", at=AT + HOUR), HOUR)
    position = replay.position("BTC")
    assert position is not None
    assert position.entry_price == Decimal("60260.2")


def test_a_wait_ended_between_two_candles_expires_once() -> None:
    replay = _waiting(timedelta(minutes=10))
    replay.expire(plain("60100"), AT)
    assert replay.position("BTC") is None
    replay.expire(plain("60100"), AT + HOUR)
    replay.expire(plain("60100"), AT + HOUR)
    position = replay.position("BTC")
    assert position is not None
    assert position.margin == Decimal("300.8005")


def test_an_expired_order_the_market_refuses_executes_nothing() -> None:
    replay = _waiting(HOUR)
    replay.expire(plain("10000000"), AT + HOUR)
    assert replay.position("BTC") is None


def test_an_order_that_only_reduces_disappears_with_its_position() -> None:
    replay = opened()
    held = replay.account.position_of("BTC")
    assert held is not None
    order = LimitPlacement.closing(held.held, None).order_on(market())
    replay.wait_at_limit(market(), order, 2, AT, HOUR)
    replay.close(plain(), Decimal(1), AT)
    replay.expire(plain(), AT + HOUR)
    assert replay.position("BTC") is None
    assert len(replay.closings) == 1


def test_a_closing_at_limit_closes_when_reached_and_keeps_its_tag() -> None:
    replay = opened()
    held = replay.account.position_of("BTC")
    assert held is not None
    order = LimitPlacement.closing(held.held, None).order_on(market())
    replay.wait_at_limit(market(), order, 2, AT, HOUR * 2, tag="inversione")
    replay.settle(plain(), candle(high="60100"), HOUR)
    [closing] = replay.closings
    assert closing.tag == "inversione"
