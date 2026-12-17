from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from autotrading.domain.orders.errors import InvalidTradedRangeError
from autotrading.domain.orders.traded_range import TradedRange, TradedSpan

NOON = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
MINUTE = timedelta(minutes=1)
PRICE = Decimal(90000)


def a_range(*spans: tuple[int, str, str]) -> TradedRange:
    """Whole minutes after noon, each with its lowest and highest price."""
    return TradedRange(
        tuple(TradedSpan(NOON + minute * MINUTE, Decimal(low), Decimal(high)) for minute, low, high in spans),
        NOON + (len(spans) + 1) * MINUTE,
    )


def test_a_trade_below_the_price_goes_beyond_a_buy() -> None:
    assert a_range((1, "89990", "90050")).went_beyond(PRICE, is_buy=True, since=NOON)


def test_a_trade_above_the_price_goes_beyond_a_sell() -> None:
    assert a_range((1, "89950", "90010")).went_beyond(PRICE, is_buy=False, since=NOON)


@pytest.mark.parametrize("is_buy", [True, False])
def test_a_trade_exactly_at_the_price_is_not_enough(is_buy: bool) -> None:
    assert not a_range((1, "90000", "90000")).went_beyond(PRICE, is_buy=is_buy, since=NOON)


def test_a_trade_on_the_other_side_of_the_price_does_not_count() -> None:
    traded = a_range((1, "90010", "90020"))

    assert not traded.went_beyond(PRICE, is_buy=True, since=NOON)
    assert traded.went_beyond(PRICE, is_buy=False, since=NOON)


def test_only_the_stretches_that_start_at_the_instant_or_after_it_count() -> None:
    traded = a_range((1, "89000", "91000"), (2, "90000", "90000"))

    assert traded.went_beyond(PRICE, is_buy=True, since=NOON + MINUTE)
    assert not traded.went_beyond(PRICE, is_buy=True, since=NOON + MINUTE + timedelta(seconds=1))
    assert not traded.went_beyond(PRICE, is_buy=False, since=NOON + 2 * MINUTE)


def test_no_stretch_traded_goes_beyond_nothing() -> None:
    assert not TradedRange((), NOON).went_beyond(PRICE, is_buy=True, since=NOON)


@pytest.mark.parametrize(("low", "high"), [("0", "10"), ("-1", "10"), ("10", "9")])
def test_a_stretch_with_prices_out_of_order_or_not_positive_is_refused(low: str, high: str) -> None:
    with pytest.raises(InvalidTradedRangeError):
        TradedSpan(NOON, Decimal(low), Decimal(high))
