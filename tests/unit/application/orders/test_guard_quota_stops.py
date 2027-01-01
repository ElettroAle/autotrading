"""The check of every minute that watches the protections of the quotas not waiting on the exchange (R1.1.10,
ADR stop-delle-quote-sull-exchange-e-sorvegliati).
"""

from decimal import Decimal

import pytest

from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.order import OrderOrigin
from autotrading.domain.orders.placed_protection import PlacedProtection
from autotrading.domain.orders.protection_order import ProtectionOrder
from tests.support.quota_protections import ACCOUNT, ALFA, BETA, STOP, TAKE_PROFIT, Bench, level


@pytest.fixture
def bench() -> Bench:
    return Bench()


def test_the_check_closes_a_quota_against_the_position_with_an_order_of_its_quantity(bench: Bench) -> None:
    bench.aligned(level(ALFA, 80), level(BETA, 130))
    bench.price(130)

    bench.guard()

    (order,) = bench.orders.orders
    sent = order.request.market_order
    assert (sent.direction, sent.size, sent.reduce_only) == (Direction.LONG, Decimal(4), False)
    assert (order.request.source.origin, order.request.source.flow_id) == (OrderOrigin.FLOW, BETA)
    ((flow_id, asset, protection, fill),) = bench.closings.recorded
    assert (flow_id, asset, protection, fill.realized_pnl) == (BETA, "SOL", "STOP_LOSS", Decimal(-120))


def test_the_check_closes_only_the_part_the_exchange_does_not_cover(bench: Bench) -> None:
    bench.aligned(level(ALFA, 80))
    bench.price(80)

    bench.guard()

    assert [order.request.market_order.size for order in bench.orders.orders] == [Decimal(4)]
    # A part of the quota is closed: its history waits for the rest.
    assert bench.closings.recorded == []


def test_the_check_leaves_a_covered_quota_to_the_exchange(bench: Bench) -> None:
    bench.hold(alfa=10)
    bench.aligned(level(ALFA, 80))
    bench.price(70)

    bench.guard()

    assert bench.orders.orders == []


def test_the_check_leaves_a_protection_of_the_whole_position_to_the_exchange(bench: Bench) -> None:
    bench.hold(alfa=10)
    order = ProtectionOrder("SOL", STOP, Direction.LONG, Decimal(80))
    order_id = bench.protection_exchange.place(bench.access, order)
    bench.protections.add(PlacedProtection(ACCOUNT, ALFA, "SOL", STOP, Decimal(80), order_id, order.client_order_id))
    bench.price(70)

    bench.guard()

    assert bench.orders.orders == []


def test_the_check_closes_at_the_take_profit(bench: Bench) -> None:
    bench.aligned(level(BETA, 70, TAKE_PROFIT))
    bench.price(70)

    bench.guard()

    assert [record[2] for record in bench.closings.recorded] == ["TAKE_PROFIT"]


def test_the_check_records_a_refused_closing_without_history(bench: Bench) -> None:
    bench.aligned(level(BETA, 130))
    bench.price(130)
    bench.exchange.rejection = "no margin"

    bench.guard()

    assert [order.execution for order in bench.orders.orders] == [None]
    assert bench.closings.recorded == []


def test_the_check_holds_the_asset_and_an_exchange_that_does_not_answer_waits_for_the_next(bench: Bench) -> None:
    bench.aligned(level(BETA, 130))
    bench.exchange.reachable = False

    bench.guard()

    assert bench.exclusion.held == [(ACCOUNT, "SOL")]
    assert bench.orders.orders == []


def test_the_check_skips_an_asset_no_longer_shared(bench: Bench) -> None:
    bench.quotas.quotas.clear()

    bench.guard()

    assert bench.orders.orders == []
