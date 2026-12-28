from dataclasses import replace
from decimal import Decimal

import pytest

from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.errors import ClosingBelowMinimumError, OrderSizeBelowStepError
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.slippage import Slippage


@pytest.mark.parametrize(("direction", "is_buy"), [(Direction.LONG, False), (Direction.SHORT, True)])
def test_the_closing_order_takes_the_opposite_side_for_the_whole_size(direction: Direction, is_buy: bool) -> None:
    order = HeldPosition("ETH", direction, Decimal("1.25"), 3, Decimal(100)).closing_order(Slippage.default())

    assert (order.coin, order.size, order.reduce_only, order.is_buy) == ("ETH", Decimal("1.25"), True, is_buy)


def test_the_closing_order_carries_the_slippage_asked() -> None:
    slippage = Slippage.percent(Decimal(1))

    assert HeldPosition("BTC", Direction.LONG, Decimal(1), 2, Decimal(100)).closing_order(slippage).slippage == slippage


# R5.4.1, ADR chiusura-parziale-in-percentuale: the part of the position a close takes.

BTC = Market("BTC", max_leverage=40, size_decimals=3, mid_price=Decimal(62000), min_order_value=Decimal(10))
HELD = HeldPosition("BTC", Direction.LONG, Decimal("0.1"), 10, Decimal(60000))


def test_a_close_of_the_whole_position_takes_its_whole_size() -> None:
    assert HELD.closing_size(Decimal(1), BTC) == Decimal("0.1")


def test_a_close_of_a_part_takes_that_fraction_of_the_size() -> None:
    assert HELD.closing_size(Decimal("0.4"), BTC) == Decimal("0.040")


def test_the_part_closed_is_rounded_down_to_the_step_of_the_exchange() -> None:
    assert HELD.closing_size(Decimal("0.33"), BTC) == Decimal("0.033")


def test_a_part_that_would_leave_less_than_the_exchange_minimum_takes_the_whole_size() -> None:
    market = replace(BTC, min_order_value=Decimal(500))

    assert HELD.closing_size(Decimal("0.95"), market) == Decimal("0.1")


def test_a_part_worth_less_than_the_exchange_minimum_is_refused() -> None:
    market = replace(BTC, min_order_value=Decimal(1000))

    with pytest.raises(ClosingBelowMinimumError) as refused:
        HELD.closing_size(Decimal("0.1"), market)

    assert str(refused.value) == "parte da chiudere sotto il minimo dell'exchange per BTC: 1000"
    assert refused.value.status_code == 400


def test_a_part_smaller_than_the_step_of_the_exchange_is_refused() -> None:
    market = replace(BTC, min_order_value=Decimal(0))

    with pytest.raises(OrderSizeBelowStepError):
        HELD.closing_size(Decimal("0.001"), market)


def test_the_closing_order_of_a_part_takes_the_size_given() -> None:
    order = HELD.closing_order(Slippage.default(), Decimal("0.04"))

    assert (order.size, order.reduce_only) == (Decimal("0.04"), True)


def test_a_size_smaller_than_the_position_takes_a_part_of_it() -> None:
    assert HELD.takes_part(Decimal("0.04"))
    assert not HELD.takes_part(Decimal("0.1"))


# Bug 869, ADR chiusura-parziale-a-limite-seguita-per-la-sola-parte: what goes to the market of a part not executed.


def test_the_rest_of_a_part_is_what_is_missing_of_it() -> None:
    assert HELD.rest_of_part(Decimal("0.02"), BTC) == Decimal("0.020")


def test_the_rest_of_a_part_is_rounded_down_to_the_step_of_the_exchange() -> None:
    assert HELD.rest_of_part(Decimal("0.0209"), BTC) == Decimal("0.020")


def test_the_rest_of_a_part_takes_the_whole_position_when_what_it_leaves_is_worth_less_than_the_minimum() -> None:
    market = replace(BTC, min_order_value=Decimal(5000))

    assert HELD.rest_of_part(Decimal("0.02"), market) == Decimal("0.1")


def test_the_rest_of_a_part_never_takes_more_than_the_position() -> None:
    assert HELD.rest_of_part(Decimal("0.3"), BTC) == Decimal("0.1")


def test_the_rest_of_a_part_worth_less_than_the_minimum_goes_nowhere() -> None:
    market = replace(BTC, min_order_value=Decimal(1000))

    assert HELD.rest_of_part(Decimal("0.01"), market) is None


def test_the_rest_of_a_part_smaller_than_the_step_goes_nowhere() -> None:
    market = replace(BTC, min_order_value=Decimal(0))

    assert HELD.rest_of_part(Decimal("0.0004"), market) is None
