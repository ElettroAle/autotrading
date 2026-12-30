"""The calls of the orders of a cycle made again after a temporary error, and the protections placed and cancelled so
that a retried one is never placed twice (ADR protezioni-ritentate-nel-ciclo).
"""

from dataclasses import replace
from decimal import Decimal
from uuid import uuid4

import pytest

from autotrading.application.orders.errors import OrderExchangeUnavailableError
from autotrading.application.orders.sending import (
    LimitOrderPlacing,
    ProtectionPlacing,
    RetriedCalls,
    cancel_protection,
    held_protections,
    leverage_refusal,
)
from autotrading.domain.errors import AutotradingError
from autotrading.domain.margin_mode import MarginMode
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.failed_order_attempt import FailedOrderAttempt
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.held_protections import HeldProtections
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.placed_protection import PlacedProtection
from autotrading.domain.orders.protection_kind import ProtectionKind
from autotrading.domain.orders.protection_order import ActiveProtection, ProtectionOrder
from autotrading.domain.orders.rejection import Rejection
from tests.fakes.order_exchange import FakeOrderExchangeAdapter, default_markets
from tests.fakes.pause import FakePauseAdapter
from tests.fakes.protection_exchange import FakeProtectionExchangeAdapter
from tests.support.exchange_connections import connection_of
from tests.support.retries import unlimited_retry
from tests.support.trading import new_access

ACCESS = new_access()
BTC = default_markets()["BTC"]
STOP = ProtectionOrder("BTC", ProtectionKind.STOP_LOSS, Direction.LONG, Decimal(57000))
UNAVAILABLE = "exchange non raggiungibile, riprovare"
ACCOUNT_ID = uuid4()
FLOW_ID = uuid4()


class _PermanentError(AutotradingError):
    declared_permanent = True

    def __init__(self) -> None:
        super().__init__("credenziali revocate")


def calls_of(waits: FakePauseAdapter) -> RetriedCalls:
    return RetriedCalls(unlimited_retry(waits))


def placed(exchange: FakeProtectionExchangeAdapter) -> list[ProtectionOrder]:
    return list(exchange.of(ACCESS.value("account_address"), STOP.asset))


def test_a_call_that_goes_through_records_no_failed_attempt() -> None:
    waits = FakePauseAdapter()
    calls = calls_of(waits)

    assert calls.run("BTC", lambda: 42) == 42
    assert calls.failed == ()
    assert waits.pauses == []


def test_a_temporary_error_is_called_again_and_its_attempt_recorded_with_the_asset() -> None:
    waits = FakePauseAdapter()
    calls = calls_of(waits)
    answers: list[int] = []

    def flaky() -> int:
        answers.append(1)
        if len(answers) == 1:
            raise OrderExchangeUnavailableError
        return len(answers)

    assert calls.run("ETH", flaky) == 2
    assert calls.failed == (FailedOrderAttempt("ETH", 1, "OrderExchangeUnavailableError", UNAVAILABLE),)
    assert waits.pauses == [5.0]


def test_an_attempt_of_no_asset_is_recorded_without_one() -> None:
    calls = calls_of(FakePauseAdapter())

    def unavailable() -> None:
        raise OrderExchangeUnavailableError

    with pytest.raises(OrderExchangeUnavailableError):
        calls.run(None, unavailable)

    assert [(attempt.asset, attempt.attempt) for attempt in calls.failed] == [
        (None, attempt) for attempt in range(1, 7)
    ]


def test_a_permanent_error_comes_out_at_once() -> None:
    waits = FakePauseAdapter()
    calls = calls_of(waits)

    def revoked() -> None:
        raise _PermanentError

    with pytest.raises(_PermanentError):
        calls.run("BTC", revoked)

    assert waits.pauses == []
    assert len(calls.failed) == 1


def test_the_first_placement_never_asks_the_exchange_for_the_protection() -> None:
    exchange = FakeProtectionExchangeAdapter()

    order_id = ProtectionPlacing(exchange, ACCESS, STOP).attempt()

    assert order_id == exchange.known[STOP.client_order_id]
    assert exchange.lookups == []


def test_a_protection_the_exchange_already_placed_is_not_placed_again() -> None:
    exchange = FakeProtectionExchangeAdapter()
    exchange.lost_placements = 1
    calls = calls_of(FakePauseAdapter())

    order_id = calls.run("BTC", ProtectionPlacing(exchange, ACCESS, STOP).attempt)

    assert order_id == exchange.known[STOP.client_order_id]
    assert exchange.placed == [STOP]
    assert exchange.lookups == [STOP.client_order_id]
    assert placed(exchange) == [STOP]


def test_a_protection_the_exchange_does_not_know_is_placed_again_with_the_same_client_order_id() -> None:
    exchange = FakeProtectionExchangeAdapter()
    exchange.unreached_placements = 1
    calls = calls_of(FakePauseAdapter())

    order_id = calls.run("BTC", ProtectionPlacing(exchange, ACCESS, STOP).attempt)

    assert order_id == exchange.known[STOP.client_order_id]
    assert [order.client_order_id for order in exchange.placed] == [STOP.client_order_id] * 2
    assert exchange.lookups == [STOP.client_order_id]
    assert placed(exchange) == [STOP]


def test_a_protection_the_exchange_refuses_is_an_outcome_never_tried_again() -> None:
    exchange = FakeProtectionExchangeAdapter()
    exchange.rejections[ProtectionKind.STOP_LOSS] = "Trigger rejected"
    waits = FakePauseAdapter()

    outcome = calls_of(waits).run("BTC", ProtectionPlacing(exchange, ACCESS, STOP).attempt)

    assert outcome == Rejection.of("Trigger rejected")
    assert exchange.placed == [STOP]
    assert waits.pauses == []


def test_a_cancellation_tried_again_of_a_protection_the_exchange_no_longer_has_goes_through() -> None:
    exchange = FakeProtectionExchangeAdapter()
    order_id = exchange.place(ACCESS, STOP)
    exchange.lost_cancellations = 1
    protection = PlacedProtection(
        ACCOUNT_ID, FLOW_ID, STOP.asset, STOP.kind, STOP.trigger_price, order_id, STOP.client_order_id
    )
    calls = calls_of(FakePauseAdapter())

    calls.run("BTC", lambda: cancel_protection(exchange, ACCESS, protection))

    assert placed(exchange) == []
    assert exchange.cancelled == [order_id]
    assert [attempt.attempt for attempt in calls.failed] == [1]


def test_a_position_held_is_read_with_the_protections_waiting_for_it() -> None:
    position = HeldPosition("BTC", Direction.LONG, Decimal("0.5"), 2, Decimal(60000))
    exchange, protections = FakeOrderExchangeAdapter(), FakeProtectionExchangeAdapter()
    exchange.hold(ACCESS, position)
    order_id = protections.place(ACCESS, STOP)

    held = held_protections(connection_of(exchange, protections), ACCESS, "BTC")

    assert held == HeldProtections(position, (ActiveProtection(order_id, STOP.kind, STOP.trigger_price),))


def test_an_asset_without_a_position_has_no_protections_to_read() -> None:
    protections = FakeProtectionExchangeAdapter()
    protections.reachable = False

    assert held_protections(connection_of(FakeOrderExchangeAdapter(), protections), ACCESS, "BTC") is None


LIMIT = LimitOrder("BTC", Direction.LONG, Decimal("0.002"), Decimal(90000))
LIMIT_MARKET = default_markets()["BTC"]


def test_the_first_placement_of_a_limit_order_never_asks_the_exchange_for_it() -> None:
    exchange = FakeOrderExchangeAdapter()

    assert LimitOrderPlacing(exchange, ACCESS, LIMIT, LIMIT_MARKET).attempt() is None

    assert exchange.limit_sent == [LIMIT]
    assert exchange.limit_priced_on == [LIMIT_MARKET]
    assert exchange.lookups == []


def test_a_limit_order_the_exchange_already_has_is_not_placed_again() -> None:
    exchange = FakeOrderExchangeAdapter()
    exchange.lost_answers = 1
    placing = LimitOrderPlacing(exchange, ACCESS, LIMIT, LIMIT_MARKET)
    with pytest.raises(OrderExchangeUnavailableError):
        placing.attempt()

    assert placing.attempt() is None

    assert exchange.limit_sent == [LIMIT]
    assert exchange.lookups == [LIMIT.id]


def test_a_limit_order_the_exchange_does_not_know_is_placed_again_with_the_same_client_order_id() -> None:
    exchange = FakeOrderExchangeAdapter()
    exchange.unreached_sendings = 1
    placing = LimitOrderPlacing(exchange, ACCESS, LIMIT, LIMIT_MARKET)
    with pytest.raises(OrderExchangeUnavailableError):
        placing.attempt()

    assert placing.attempt() is None

    assert exchange.limit_sent == [LIMIT, LIMIT]
    assert LIMIT.id in exchange.resting


def test_a_limit_order_the_exchange_refuses_is_an_outcome_never_tried_again() -> None:
    exchange = FakeOrderExchangeAdapter()
    exchange.limit_rejections = ["Insufficient margin"]

    assert LimitOrderPlacing(exchange, ACCESS, LIMIT, LIMIT_MARKET).attempt() == Rejection.of("Insufficient margin")

    assert exchange.limit_sent == [LIMIT]


def test_a_leverage_the_exchange_refuses_is_a_refusal_with_its_message() -> None:
    exchange = FakeOrderExchangeAdapter()
    exchange.leverage_rejection = "Cannot set leverage"

    assert leverage_refusal(exchange, ACCESS, BTC, 3) == Rejection.of("Cannot set leverage")


@pytest.mark.parametrize(
    ("chosen", "isolated_only", "opened"),
    [
        (MarginMode.ISOLATED, False, MarginMode.ISOLATED),
        (MarginMode.CROSS, False, MarginMode.CROSS),
        (MarginMode.CROSS, True, MarginMode.ISOLATED),
    ],
)
def test_a_leverage_is_set_with_the_margin_mode_of_the_account_and_of_the_asset(
    chosen: MarginMode, isolated_only: bool, opened: MarginMode
) -> None:
    exchange = FakeOrderExchangeAdapter()
    access = replace(ACCESS, margin_mode=chosen)

    assert leverage_refusal(exchange, access, replace(BTC, isolated_only=isolated_only), 3) is None

    assert exchange.margins[ACCESS.value("account_address"), "BTC"] is opened
