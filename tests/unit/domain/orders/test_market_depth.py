from decimal import Decimal

import pytest

from autotrading.domain.orders.errors import InvalidMarketDepthError
from autotrading.domain.orders.market_depth import DepthLevel, MarketDepth
from autotrading.domain.orders.slippage import Slippage

BEYOND = Slippage(Decimal("0.001"))


def levels(*pairs: tuple[str, str]) -> tuple[DepthLevel, ...]:
    return tuple(DepthLevel(Decimal(price), Decimal(size)) for price, size in pairs)


def a_depth() -> MarketDepth:
    return MarketDepth(
        bids=levels(("89990", "0.002"), ("89960", "0.002")),
        asks=levels(("90000", "0.001"), ("90030", "0.002")),
    )


def test_a_buy_pays_the_average_of_the_asks_that_fill_it() -> None:
    assert a_depth().average_price(is_buy=True, size=Decimal("0.003"), beyond=BEYOND) == Decimal(90020)


def test_a_sell_gets_the_average_of_the_bids_that_fill_it() -> None:
    assert a_depth().average_price(is_buy=False, size=Decimal("0.003"), beyond=BEYOND) == Decimal(89980)


def test_an_order_within_the_best_level_executes_at_its_price() -> None:
    assert a_depth().average_price(is_buy=True, size=Decimal("0.0005"), beyond=BEYOND) == Decimal(90000)


def test_an_order_that_empties_a_level_exactly_stops_there() -> None:
    assert a_depth().average_price(is_buy=False, size=Decimal("0.002"), beyond=BEYOND) == Decimal(89990)


def test_a_buy_larger_than_the_levels_pays_the_rest_above_the_last_level() -> None:
    depth = MarketDepth(bids=(), asks=levels(("90000", "0.001")))

    assert depth.average_price(is_buy=True, size=Decimal("0.002"), beyond=BEYOND) == Decimal(90045)


def test_a_sell_larger_than_the_levels_gets_the_rest_below_the_last_level() -> None:
    depth = MarketDepth(bids=levels(("90000", "0.001")), asks=())

    assert depth.average_price(is_buy=False, size=Decimal("0.002"), beyond=BEYOND) == Decimal(89955)


@pytest.mark.parametrize("is_buy", [True, False])
def test_a_side_without_levels_gives_no_price(is_buy: bool) -> None:
    depth = MarketDepth(bids=(), asks=())

    assert depth.average_price(is_buy=is_buy, size=Decimal("0.002"), beyond=BEYOND) is None


@pytest.mark.parametrize(("price", "size"), [("0", "1"), ("-1", "1"), ("1", "0"), ("1", "-1")])
def test_a_level_has_a_positive_price_and_size(price: str, size: str) -> None:
    with pytest.raises(InvalidMarketDepthError):
        DepthLevel(Decimal(price), Decimal(size))


def test_the_bids_go_from_the_highest_price_down() -> None:
    with pytest.raises(InvalidMarketDepthError):
        MarketDepth(bids=levels(("89960", "0.002"), ("89990", "0.002")), asks=())


def test_the_asks_go_from_the_lowest_price_up() -> None:
    with pytest.raises(InvalidMarketDepthError):
        MarketDepth(bids=(), asks=levels(("90030", "0.002"), ("90000", "0.001")))


def test_the_best_price_of_a_side_is_its_first_level_the_bids_for_a_buy_and_the_asks_for_a_sell() -> None:
    depth = MarketDepth(
        bids=(DepthLevel(Decimal(100), Decimal(1)), DepthLevel(Decimal(99), Decimal(1))),
        asks=(DepthLevel(Decimal(101), Decimal(1)), DepthLevel(Decimal(102), Decimal(1))),
    )

    assert depth.best_price(is_buy=True) == Decimal(100)
    assert depth.best_price(is_buy=False) == Decimal(101)


def test_a_side_without_levels_has_no_best_price() -> None:
    assert MarketDepth(bids=(), asks=()).best_price(is_buy=True) is None
