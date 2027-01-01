from decimal import Decimal

import pytest

from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.protection_kind import ProtectionKind
from autotrading.domain.orders.protection_order import ProtectionOrder


@pytest.mark.parametrize(("direction", "buys"), [(Direction.LONG, False), (Direction.SHORT, True)])
def test_a_protection_closes_its_position_selling_a_long_and_buying_a_short(direction: Direction, buys: bool) -> None:
    order = ProtectionOrder("BTC", ProtectionKind.STOP_LOSS, direction, Decimal(57000))

    assert order.is_buy is buys


def test_every_protection_has_its_own_client_order_id() -> None:
    first = ProtectionOrder("BTC", ProtectionKind.STOP_LOSS, Direction.LONG, Decimal(57000))
    second = ProtectionOrder("BTC", ProtectionKind.TAKE_PROFIT, Direction.LONG, Decimal(63000))

    assert first.client_order_id != second.client_order_id


def test_a_stop_loss_of_a_long_is_hit_at_or_below_its_price() -> None:
    stop = ProtectionOrder("BTC", ProtectionKind.STOP_LOSS, Direction.LONG, Decimal(88000))

    assert stop.reached_by(Decimal(88000))
    assert not stop.reached_by(Decimal(88001))


def test_a_take_profit_of_a_long_is_hit_at_or_above_its_price() -> None:
    target = ProtectionOrder("BTC", ProtectionKind.TAKE_PROFIT, Direction.LONG, Decimal(95000))

    assert target.reached_by(Decimal(95000))
    assert not target.reached_by(Decimal(94999))


def test_a_stop_loss_of_a_short_is_hit_at_or_above_its_price() -> None:
    stop = ProtectionOrder("BTC", ProtectionKind.STOP_LOSS, Direction.SHORT, Decimal(92000))

    assert stop.reached_by(Decimal(92000))
    assert not stop.reached_by(Decimal(91999))


def test_a_take_profit_of_a_short_is_hit_at_or_below_its_price() -> None:
    target = ProtectionOrder("BTC", ProtectionKind.TAKE_PROFIT, Direction.SHORT, Decimal(85000))

    assert target.reached_by(Decimal(85000))
    assert not target.reached_by(Decimal(85001))


@pytest.mark.parametrize(("size", "direction"), [("2", Direction.LONG), ("-2", Direction.SHORT)])
def test_the_sign_of_a_quantity_gives_its_direction(size: str, direction: Direction) -> None:
    assert Direction.of_size(Decimal(size)) is direction
