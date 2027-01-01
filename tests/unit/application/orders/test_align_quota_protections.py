"""The protections of a shared asset set from the quotas of its flows (R1.1.10, ADR
stop-delle-quote-sull-exchange-e-sorvegliati).
"""

from decimal import Decimal

import pytest

from autotrading.application.orders.align_quota_protections import (
    ProtectionRefusal,
)
from autotrading.domain.orders.client_order_id import ClientOrderId
from autotrading.domain.orders.placed_protection import PlacedProtection
from tests.support.quota_protections import ACCOUNT, ALFA, BETA, STOP, TAKE_PROFIT, Bench, level


@pytest.fixture
def bench() -> Bench:
    return Bench()


def test_nothing_is_done_for_an_asset_not_shared(bench: Bench) -> None:
    bench.quotas.quotas.clear()

    assert bench.aligned(level(ALFA, 80)) is None
    assert (bench.resting(), bench.recorded()) == ([], [])


def test_the_quota_along_the_position_waits_on_the_exchange_for_the_net_quantity(bench: Bench) -> None:
    assert bench.aligned(level(ALFA, 80), level(BETA, 130)) == ()

    assert bench.resting() == [(STOP, Decimal(80), Decimal(6))]
    assert bench.recorded() == sorted([(ALFA, STOP, Decimal(80), Decimal(6)), (BETA, STOP, Decimal(130), None)])


def test_an_aligned_asset_sends_nothing_more(bench: Bench) -> None:
    bench.aligned(level(ALFA, 80), level(BETA, 130))

    bench.aligned()

    assert len(bench.protection_exchange.placed) == 1
    assert bench.protection_exchange.cancelled == []


def test_a_new_quantity_replaces_the_order_placing_the_new_one_first(bench: Bench) -> None:
    bench.aligned(level(ALFA, 80))
    bench.hold(alfa=10)

    bench.aligned()

    assert bench.resting() == [(STOP, Decimal(80), Decimal(10))]
    assert len(bench.protection_exchange.cancelled) == 1


def test_a_refused_level_leaves_the_previous_one_in_force(bench: Bench) -> None:
    bench.aligned(level(ALFA, 80))
    bench.protection_exchange.rejections[STOP] = "no"

    refusals = bench.aligned(level(ALFA, 90))

    assert refusals == (ProtectionRefusal(ALFA, STOP, "no"),)
    assert bench.resting() == [(STOP, Decimal(80), Decimal(6))]
    assert bench.recorded() == [(ALFA, STOP, Decimal(80), Decimal(6))]


def test_a_removed_level_and_a_flow_without_a_quota_lose_their_protections(bench: Bench) -> None:
    bench.aligned(level(ALFA, 80), level(ALFA, 150, TAKE_PROFIT), level(BETA, 130))
    bench.hold(alfa=10)

    bench.aligned(level(ALFA, None, TAKE_PROFIT))

    assert bench.resting() == [(STOP, Decimal(80), Decimal(10))]
    assert bench.recorded() == [(ALFA, STOP, Decimal(80), Decimal(10))]


def test_a_level_the_price_reached_is_left_to_the_exchange(bench: Bench) -> None:
    bench.aligned(level(ALFA, 80))
    bench.price(79)
    bench.hold(alfa=10)

    bench.aligned()

    assert bench.resting() == [(STOP, Decimal(80), Decimal(6))]


def test_a_protection_of_the_whole_position_is_replaced_by_one_of_the_quota(bench: Bench) -> None:
    bench.protections.add(PlacedProtection(ACCOUNT, ALFA, "SOL", STOP, Decimal(80), "old", ClientOrderId.new()))

    bench.aligned()

    assert bench.resting() == [(STOP, Decimal(80), Decimal(6))]
