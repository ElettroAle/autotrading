from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from autotrading.application.orders.cancel_protections import CancelProtectionsUseCase
from autotrading.application.orders.errors import OrderExchangeUnavailableError, UnsupportedOrderExchangeError
from autotrading.application.orders.execute_flow_orders import (
    ExecuteFlowOrdersCommand,
    ExecuteFlowOrdersUseCase,
    FlowOrderProtection,
    FlowOrdersOutcome,
)
from autotrading.application.orders.place_waiting_order import PlaceWaitingOrderUseCase
from autotrading.application.orders.protect_flow_position import ProtectFlowPositionUseCase
from autotrading.application.orders.update_flow_protection import UpdateFlowProtectionUseCase
from autotrading.domain.margin_mode import MarginMode
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.errors import LeverageAboveMaximumError
from autotrading.domain.orders.failed_order_attempt import FailedOrderAttempt
from autotrading.domain.orders.flow_link import FlowLink
from autotrading.domain.orders.flow_order import FlowClosing, FlowOpening, FlowOrder, FlowUpdate
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.market_depth import DepthLevel, MarketDepth
from autotrading.domain.orders.order import OrderOrigin, OrderSource, OrderStatus
from autotrading.domain.orders.protection_kind import ProtectionKind
from autotrading.domain.orders.protection_note import ProtectionNote
from autotrading.domain.orders.protection_request import ProtectionRequest
from autotrading.domain.orders.slippage import Slippage
from tests.fakes.cycles import FakeClockAdapter
from tests.fakes.order_exchange import FakeOrderExchangeAdapter
from tests.fakes.order_repository import InMemoryOrderRepositoryAdapter
from tests.fakes.pause import FakePauseAdapter
from tests.fakes.protection_exchange import FakeProtectionExchangeAdapter
from tests.fakes.protection_repository import InMemoryProtectionRepositoryAdapter, ProtectionStore
from tests.fakes.trading_access import TENANT, FakeTradingAccessAdapter
from tests.fakes.waiting_orders import InMemoryWaitingOrderRepositoryAdapter, WaitingOrderStore
from tests.support.exchange_connections import connection_of
from tests.support.retries import unlimited_retry
from tests.support.shared_assets import alignment, no_shared_assets
from tests.support.trading import HYPERLIQUID, ORDER_BOOK, new_access

SLIPPAGE = Slippage.percent(Decimal(2))
FLOW_ID = UUID("7d0c6a52-4b0e-4f7e-9c55-2f1d0b8e6a11")
PLANNED_AT = datetime(2026, 11, 12, 10, 15, tzinfo=UTC)
DEFAULT_PROTECTION = ProtectionRequest(None, None, Decimal(5), None)
BTC = FlowOpening("BTC", Direction.SHORT, Decimal(200), 3, DEFAULT_PROTECTION)
ETH = FlowOpening("ETH", Direction.LONG, Decimal(100), 2, DEFAULT_PROTECTION)


@pytest.fixture
def exchange() -> FakeOrderExchangeAdapter:
    return FakeOrderExchangeAdapter()


@pytest.fixture
def waiting() -> WaitingOrderStore:
    return WaitingOrderStore()


@pytest.fixture
def orders() -> InMemoryOrderRepositoryAdapter:
    return InMemoryOrderRepositoryAdapter()


@pytest.fixture
def accesses() -> FakeTradingAccessAdapter:
    return FakeTradingAccessAdapter()


@pytest.fixture
def account_id(accesses: FakeTradingAccessAdapter) -> UUID:
    account_id = uuid4()
    accesses.accesses[account_id] = new_access()
    return account_id


@pytest.fixture
def protection_exchange() -> FakeProtectionExchangeAdapter:
    return FakeProtectionExchangeAdapter()


@pytest.fixture
def protections() -> InMemoryProtectionRepositoryAdapter:
    return InMemoryProtectionRepositoryAdapter(ProtectionStore(), TENANT)


@pytest.fixture
def waits() -> FakePauseAdapter:
    return FakePauseAdapter()


@pytest.fixture
def use_case(  # noqa: PLR0917 - the fakes behind the use case
    accesses: FakeTradingAccessAdapter,
    exchange: FakeOrderExchangeAdapter,
    orders: InMemoryOrderRepositoryAdapter,
    protection_exchange: FakeProtectionExchangeAdapter,
    protections: InMemoryProtectionRepositoryAdapter,
    waits: FakePauseAdapter,
    waiting: WaitingOrderStore,
) -> ExecuteFlowOrdersUseCase:
    return a_use_case(accesses, exchange, orders, (protection_exchange, protections), waits, waiting=waiting)


def a_use_case(
    accesses: FakeTradingAccessAdapter,
    exchange: FakeOrderExchangeAdapter,
    orders: InMemoryOrderRepositoryAdapter,
    protection: tuple[FakeProtectionExchangeAdapter, InMemoryProtectionRepositoryAdapter],
    waits: FakePauseAdapter,
    *,
    waiting: WaitingOrderStore | None = None,
) -> ExecuteFlowOrdersUseCase:
    protections = protection[1]
    exchanges = {HYPERLIQUID: connection_of(exchange, protection[0])}
    return ExecuteFlowOrdersUseCase(
        accesses.use_case,
        exchanges,
        orders,
        SLIPPAGE,
        FlowOrderProtection(
            ProtectFlowPositionUseCase(
                exchanges, protections, orders, SLIPPAGE, no_shared_assets(), alignment(exchanges, protections)
            ),
            CancelProtectionsUseCase(accesses.use_case, exchanges, protections),
            UpdateFlowProtectionUseCase(exchanges, protections, no_shared_assets(), alignment(exchanges, protections)),
            alignment(exchanges, protections),
        ),
        unlimited_retry(waits),
        PlaceWaitingOrderUseCase(
            exchanges,
            InMemoryWaitingOrderRepositoryAdapter(waiting or WaitingOrderStore(), TENANT),
            orders,
            SLIPPAGE,
            FakeClockAdapter(PLANNED_AT),
        ),
        no_shared_assets(),
    )


def address(accesses: FakeTradingAccessAdapter, account_id: UUID) -> str:
    return accesses.accesses[account_id].value("account_address")


def command(account_id: UUID, *orders: FlowOrder) -> ExecuteFlowOrdersCommand:
    return ExecuteFlowOrdersCommand(account_id, FLOW_ID, PLANNED_AT, orders)


def hold_eth(exchange: FakeOrderExchangeAdapter, accesses: FakeTradingAccessAdapter, account_id: UUID) -> None:
    exchange.hold(accesses.accesses[account_id], HeldPosition("ETH", Direction.LONG, Decimal("0.5"), 4, Decimal(100)))


def test_an_opening_is_sized_at_the_market_with_its_leverage_and_slippage(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    accesses: FakeTradingAccessAdapter,
    account_id: UUID,
) -> None:
    (order,) = use_case.execute(command(account_id, BTC)).orders

    (sent,) = exchange.sent
    assert (sent.coin, sent.direction, sent.size, sent.slippage, sent.reduce_only) == (
        "BTC",
        Direction.SHORT,
        Decimal("0.00200"),
        SLIPPAGE,
        False,
    )
    assert exchange.leverages[accesses.accesses[account_id].value("account_address"), "BTC"] == 3
    assert exchange.margins[accesses.accesses[account_id].value("account_address"), "BTC"] is MarginMode.ISOLATED
    assert (order.request.leverage, order.request.account_id, order.status) == (3, account_id, OrderStatus.FILLED)


def test_each_order_is_linked_to_the_flow_the_cycle_and_the_decision_on_its_asset(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    accesses: FakeTradingAccessAdapter,
    account_id: UUID,
) -> None:
    hold_eth(exchange, accesses, account_id)

    closing, opening = use_case.execute(command(account_id, BTC, FlowClosing("ETH"))).orders

    assert closing.request.source == OrderSource(OrderOrigin.FLOW, flow=FlowLink(FLOW_ID, PLANNED_AT, "ETH"))
    assert opening.request.source == OrderSource(OrderOrigin.FLOW, flow=FlowLink(FLOW_ID, PLANNED_AT, "BTC"))


def test_a_closing_closes_the_whole_position_with_its_leverage(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    accesses: FakeTradingAccessAdapter,
    account_id: UUID,
) -> None:
    hold_eth(exchange, accesses, account_id)

    (order,) = use_case.execute(command(account_id, FlowClosing("ETH"))).orders

    (sent,) = exchange.sent
    assert (sent.coin, sent.direction, sent.size, sent.reduce_only) == ("ETH", Direction.LONG, Decimal("0.5"), True)
    assert (order.request.leverage, order.status) == (4, OrderStatus.FILLED)


def test_every_order_is_recorded_with_the_real_outcome_in_the_sending_order(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    accesses: FakeTradingAccessAdapter,
    orders: InMemoryOrderRepositoryAdapter,
    account_id: UUID,
) -> None:
    hold_eth(exchange, accesses, account_id)
    exchange.fill_at = (Decimal(100050), Decimal("0.04"))

    executed = use_case.execute(command(account_id, BTC, FlowClosing("ETH"))).orders

    assert orders.orders == list(executed)
    assert [order.request.market_order.coin for order in orders.orders] == ["ETH", "BTC"]
    assert [(order.execution.average_price, order.execution.fee) for order in executed if order.execution] == [
        (Decimal(100050), Decimal("0.04")),
        (Decimal(100050), Decimal("0.04")),
    ]


def test_a_refused_order_is_recorded_and_the_next_ones_are_sent(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    accesses: FakeTradingAccessAdapter,
    account_id: UUID,
) -> None:
    hold_eth(exchange, accesses, account_id)
    exchange.closing_rejection = "Order rejected"

    closing, opening = use_case.execute(command(account_id, FlowClosing("ETH"), BTC)).orders

    assert closing.status is OrderStatus.REJECTED
    assert closing.rejection is not None
    assert closing.rejection.exchange_message == "Order rejected"
    assert opening.status is OrderStatus.FILLED


def test_a_refused_leverage_is_a_refused_order_and_the_next_ones_go_on(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    orders: InMemoryOrderRepositoryAdapter,
    account_id: UUID,
) -> None:
    exchange.leverage_rejection = "Invalid leverage value"

    refused, other = use_case.execute(command(account_id, BTC, ETH)).orders

    assert refused.status is OrderStatus.REJECTED
    assert refused.rejection is not None
    assert refused.rejection.exchange_message == "Invalid leverage value"
    assert refused.request.market_order.size == Decimal("0.00200")
    assert other.request.market_order.coin == "ETH"
    assert exchange.sent == []
    assert orders.orders == [refused, other]


def test_a_closing_without_a_position_on_the_exchange_sends_nothing(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    orders: InMemoryOrderRepositoryAdapter,
    account_id: UUID,
) -> None:
    executed = use_case.execute(command(account_id, FlowClosing("ETH"), BTC)).orders

    assert [order.request.market_order.coin for order in executed] == ["BTC"]
    assert [order.coin for order in exchange.sent] == ["BTC"]
    assert len(orders.orders) == 1


def test_an_unreachable_exchange_stops_the_orders_and_keeps_the_ones_already_sent(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    accesses: FakeTradingAccessAdapter,
    orders: InMemoryOrderRepositoryAdapter,
    account_id: UUID,
) -> None:
    hold_eth(exchange, accesses, account_id)
    exchange.unreachable_after_orders = 1

    with pytest.raises(OrderExchangeUnavailableError):
        use_case.execute(command(account_id, FlowClosing("ETH"), BTC))

    assert [order.request.market_order.coin for order in orders.orders] == ["ETH"]


# ADR-errori-temporanei-ritentati-in-ogni-passo-del-ciclo: the sending that failed goes again, never the orders done.
def test_an_order_the_exchange_never_got_is_sent_again_with_the_same_client_order_id(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    orders: InMemoryOrderRepositoryAdapter,
    waits: FakePauseAdapter,
    account_id: UUID,
) -> None:
    exchange.unreached_sendings = 1

    outcome = use_case.execute(command(account_id, BTC))

    first, again = exchange.sent
    assert first.id == again.id
    assert exchange.lookups == [first.id]
    assert [order.status for order in orders.orders] == [OrderStatus.FILLED]
    assert waits.pauses == [5.0]
    assert outcome.failed_attempts == (
        FailedOrderAttempt("BTC", 1, "OrderExchangeUnavailableError", str(OrderExchangeUnavailableError())),
    )


def test_an_order_the_exchange_already_executed_is_not_sent_again(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    orders: InMemoryOrderRepositoryAdapter,
    account_id: UUID,
) -> None:
    exchange.lost_answers = 1

    use_case.execute(command(account_id, BTC))

    (sent,) = exchange.sent
    assert exchange.lookups == [sent.id]
    (order,) = orders.orders
    assert (order.status, order.execution) == (OrderStatus.FILLED, exchange.executions[sent.id])


def test_only_the_sending_that_failed_goes_again_never_the_orders_done_before(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    accesses: FakeTradingAccessAdapter,
    orders: InMemoryOrderRepositoryAdapter,
    account_id: UUID,
) -> None:
    hold_eth(exchange, accesses, account_id)
    exchange.observers.append(lambda _access, order, _execution: _fail_next_if(exchange, order.coin == "ETH"))

    use_case.execute(command(account_id, FlowClosing("ETH"), BTC))

    assert [order.coin for order in exchange.sent] == ["ETH", "BTC", "BTC"]
    assert [order.request.market_order.coin for order in orders.orders] == ["ETH", "BTC"]


def test_an_exchange_that_stays_unreachable_fails_after_six_sendings_of_the_same_order(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    orders: InMemoryOrderRepositoryAdapter,
    waits: FakePauseAdapter,
    account_id: UUID,
) -> None:
    exchange.unreached_sendings = 6

    with pytest.raises(OrderExchangeUnavailableError):
        use_case.execute(command(account_id, BTC))

    assert len(exchange.sent) == 6
    assert len({order.id for order in exchange.sent}) == 1
    assert orders.orders == []
    assert waits.pauses == [5.0, 15.0, 30.0, 60.0, 120.0]


def test_a_reading_of_the_exchange_that_fails_once_is_read_again(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    accesses: FakeTradingAccessAdapter,
    account_id: UUID,
) -> None:
    hold_eth(exchange, accesses, account_id)
    exchange.unreached_readings = 1

    outcome = use_case.execute(command(account_id, FlowClosing("ETH")))

    assert [order.coin for order in exchange.sent] == ["ETH"]
    assert [(attempt.asset, attempt.attempt) for attempt in outcome.failed_attempts] == [("ETH", 1)]


def test_a_market_that_fails_once_is_read_again_before_the_opening(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    account_id: UUID,
) -> None:
    exchange.unreached_readings = 1

    outcome = use_case.execute(command(account_id, BTC))

    assert [order.coin for order in exchange.sent] == ["BTC"]
    assert [(attempt.asset, attempt.attempt) for attempt in outcome.failed_attempts] == [("BTC", 1)]


def test_a_refused_leverage_is_not_asked_again(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    waits: FakePauseAdapter,
    account_id: UUID,
) -> None:
    exchange.leverage_rejection = "Invalid leverage value"

    outcome = use_case.execute(command(account_id, BTC))

    assert (waits.pauses, outcome.failed_attempts) == ([], ())


def _fail_next_if(exchange: FakeOrderExchangeAdapter, condition: bool) -> None:
    """After the order that meets the condition the next sending never reaches the exchange, once."""
    if condition:
        exchange.unreached_sendings = 1


def test_an_exchange_the_platform_does_not_support_sends_nothing(
    exchange: FakeOrderExchangeAdapter,
    orders: InMemoryOrderRepositoryAdapter,
    accesses: FakeTradingAccessAdapter,
) -> None:
    account_id = uuid4()
    accesses.accesses[account_id] = new_access("Binance")
    unprotected = (FakeProtectionExchangeAdapter(), InMemoryProtectionRepositoryAdapter(ProtectionStore(), TENANT))
    use_case = a_use_case(accesses, exchange, orders, unprotected, FakePauseAdapter())

    with pytest.raises(UnsupportedOrderExchangeError):
        use_case.execute(command(account_id, BTC))

    assert (exchange.sent, orders.orders) == ([], [])


def test_a_cycle_without_orders_never_opens_the_access_to_the_account(use_case: ExecuteFlowOrdersUseCase) -> None:
    # An account that cannot be opened would raise: without orders nothing asks for it.
    assert use_case.execute(command(uuid4())) == FlowOrdersOutcome()


def test_a_leverage_beyond_the_maximum_of_the_asset_sends_nothing(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    orders: InMemoryOrderRepositoryAdapter,
    account_id: UUID,
) -> None:
    with pytest.raises(LeverageAboveMaximumError):
        use_case.execute(command(account_id, FlowOpening("BTC", Direction.LONG, Decimal(100), 41, DEFAULT_PROTECTION)))

    assert (exchange.sent, exchange.leverages, orders.orders) == ([], {}, [])


# The protection of the positions (R3.1.2)


def test_an_executed_opening_gets_its_default_stop_loss_on_the_real_entry_price(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    protection_exchange: FakeProtectionExchangeAdapter,
    protections: InMemoryProtectionRepositoryAdapter,
    account_id: UUID,
) -> None:
    exchange.fill_at = (Decimal(100000), Decimal("0.04"))

    outcome = use_case.execute(command(account_id, BTC))

    [stop] = protection_exchange.placed
    assert (stop.asset, stop.kind, stop.closing_direction, stop.trigger_price, stop.is_buy) == (
        "BTC",
        ProtectionKind.STOP_LOSS,
        Direction.SHORT,
        Decimal(105000),
        True,
    )
    [recorded] = protections.placed(account_id, "BTC")
    assert (recorded.flow_id, recorded.client_order_id, recorded.trigger_price) == (
        FLOW_ID,
        stop.client_order_id,
        Decimal(105000),
    )
    assert (outcome.notes, outcome.unprotected) == ((), frozenset())


def test_the_exit_plan_of_the_agent_places_its_stop_and_its_take_profit(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    protection_exchange: FakeProtectionExchangeAdapter,
    account_id: UUID,
) -> None:
    exchange.fill_at = (Decimal(100000), Decimal("0.04"))
    plan = ProtectionRequest(Decimal(97000), Decimal(108000), Decimal(5), None)

    use_case.execute(command(account_id, FlowOpening("BTC", Direction.LONG, Decimal(200), 3, plan)))

    assert [(order.kind, order.trigger_price, order.is_buy) for order in protection_exchange.placed] == [
        (ProtectionKind.STOP_LOSS, Decimal(97000), False),
        (ProtectionKind.TAKE_PROFIT, Decimal(108000), False),
    ]


def test_a_stop_loss_the_exchange_refuses_closes_the_position_at_once(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    protection_exchange: FakeProtectionExchangeAdapter,
    orders: InMemoryOrderRepositoryAdapter,
    account_id: UUID,
) -> None:
    protection_exchange.rejections[ProtectionKind.STOP_LOSS] = "Invalid trigger price"

    outcome = use_case.execute(command(account_id, BTC))

    opening, closing = outcome.orders
    assert closing.request.market_order.reduce_only
    assert closing.request.source == opening.request.source
    assert orders.orders == [opening, closing]
    assert exchange.positions == {}
    assert outcome.unprotected == frozenset({closing.id})
    assert outcome.notes == (
        ProtectionNote("BTC", "posizione BTC chiusa: stop loss non piazzato, Invalid trigger price"),
    )


def test_a_take_profit_the_exchange_refuses_leaves_the_position_with_its_stop(
    use_case: ExecuteFlowOrdersUseCase,
    protection_exchange: FakeProtectionExchangeAdapter,
    protections: InMemoryProtectionRepositoryAdapter,
    account_id: UUID,
) -> None:
    protection_exchange.rejections[ProtectionKind.TAKE_PROFIT] = "Invalid trigger price"
    defaults = ProtectionRequest(None, None, Decimal(5), Decimal(8))

    outcome = use_case.execute(command(account_id, FlowOpening("BTC", Direction.LONG, Decimal(200), 3, defaults)))

    assert len(outcome.orders) == 1
    assert [protection.kind for protection in protections.placed(account_id, "BTC")] == [ProtectionKind.STOP_LOSS]
    assert outcome.notes == (ProtectionNote("BTC", "take profit non piazzato su BTC, Invalid trigger price"),)


def test_a_refused_opening_gets_no_protection(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    protection_exchange: FakeProtectionExchangeAdapter,
    account_id: UUID,
) -> None:
    exchange.rejection = "Insufficient margin"

    use_case.execute(command(account_id, BTC))

    assert protection_exchange.placed == []


def test_an_executed_closing_cancels_the_protections_of_the_position(
    use_case: ExecuteFlowOrdersUseCase,
    accesses: FakeTradingAccessAdapter,
    protection_exchange: FakeProtectionExchangeAdapter,
    protections: InMemoryProtectionRepositoryAdapter,
    account_id: UUID,
) -> None:
    use_case.execute(command(account_id, ETH))
    [stop_id] = [each.order_id for each in protection_exchange.resting[address(accesses, account_id), "ETH"]]

    use_case.execute(command(account_id, FlowClosing("ETH")))

    assert protection_exchange.cancelled == [stop_id]
    assert protections.placed(account_id, "ETH") == ()


def test_a_protection_already_gone_from_the_exchange_is_only_forgotten(
    use_case: ExecuteFlowOrdersUseCase,
    accesses: FakeTradingAccessAdapter,
    protection_exchange: FakeProtectionExchangeAdapter,
    protections: InMemoryProtectionRepositoryAdapter,
    account_id: UUID,
) -> None:
    use_case.execute(command(account_id, ETH))
    protection_exchange.execute(address(accesses, account_id), "ETH", ProtectionKind.STOP_LOSS)

    use_case.execute(command(account_id, FlowClosing("ETH")))

    assert protection_exchange.cancelled == []
    assert protections.placed(account_id, "ETH") == ()


def test_a_refused_closing_keeps_the_protections_of_the_position(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    protection_exchange: FakeProtectionExchangeAdapter,
    protections: InMemoryProtectionRepositoryAdapter,
    account_id: UUID,
) -> None:
    use_case.execute(command(account_id, ETH))
    exchange.closing_rejection = "Order rejected"

    use_case.execute(command(account_id, FlowClosing("ETH")))

    assert protection_exchange.cancelled == []
    assert len(protections.placed(account_id, "ETH")) == 1


def test_an_update_replaces_the_protection_and_sends_no_order(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    protection_exchange: FakeProtectionExchangeAdapter,
    accesses: FakeTradingAccessAdapter,
    account_id: UUID,
) -> None:
    hold_eth(exchange, accesses, account_id)
    update = FlowUpdate("ETH", ProtectionRequest(Decimal(98), None, Decimal(5), None), remove_target=False)

    outcome = use_case.execute(command(account_id, update))

    assert outcome == FlowOrdersOutcome((), (ProtectionNote("ETH", "stop ETH da nessuno a 98"),))
    assert exchange.sent == []
    assert [
        (order.kind, order.trigger_price) for order in protection_exchange.of(address(accesses, account_id), "ETH")
    ] == [(ProtectionKind.STOP_LOSS, Decimal(98))]


def test_an_update_goes_after_the_closings_and_before_the_openings(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    protection_exchange: FakeProtectionExchangeAdapter,
    accesses: FakeTradingAccessAdapter,
    account_id: UUID,
) -> None:
    hold_eth(exchange, accesses, account_id)
    update = FlowUpdate("ETH", ProtectionRequest(Decimal(98), None, Decimal(5), None), remove_target=False)

    use_case.execute(command(account_id, BTC, update))

    assert [order.asset for order in protection_exchange.placed] == ["ETH", "BTC"]


# ADR-protezioni-ritentate-nel-ciclo: the access, the protections and their cancellations are retried in the cycle,
# and a protection retried is never placed twice.


def test_an_access_to_the_account_that_fails_once_is_opened_again(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    accesses: FakeTradingAccessAdapter,
    waits: FakePauseAdapter,
    account_id: UUID,
) -> None:
    accesses.unreached_openings = 1

    outcome = use_case.execute(command(account_id, BTC))

    assert [order.coin for order in exchange.sent] == ["BTC"]
    assert waits.pauses == [5.0]
    assert outcome.failed_attempts == (
        FailedOrderAttempt(None, 1, "AccountsUnavailableError", "conti non raggiungibili"),
    )


def test_a_stop_loss_the_exchange_never_got_is_placed_again_with_the_same_client_order_id(  # noqa: PLR0917 - fakes
    use_case: ExecuteFlowOrdersUseCase,
    protection_exchange: FakeProtectionExchangeAdapter,
    protections: InMemoryProtectionRepositoryAdapter,
    accesses: FakeTradingAccessAdapter,
    waits: FakePauseAdapter,
    account_id: UUID,
) -> None:
    protection_exchange.unreached_placements = 1

    outcome = use_case.execute(command(account_id, BTC))

    first, again = protection_exchange.placed
    assert first.client_order_id == again.client_order_id
    assert protection_exchange.lookups == [first.client_order_id]
    assert protection_exchange.of(address(accesses, account_id), "BTC") == (first,)
    [recorded] = protections.placed(account_id, "BTC")
    assert recorded.exchange_order_id == protection_exchange.known[first.client_order_id]
    assert waits.pauses == [5.0]
    assert outcome.failed_attempts == (
        FailedOrderAttempt("BTC", 1, "OrderExchangeUnavailableError", str(OrderExchangeUnavailableError())),
    )
    assert outcome.unprotected == frozenset()


def test_a_stop_loss_the_exchange_placed_without_answering_is_not_placed_twice(
    use_case: ExecuteFlowOrdersUseCase,
    protection_exchange: FakeProtectionExchangeAdapter,
    protections: InMemoryProtectionRepositoryAdapter,
    accesses: FakeTradingAccessAdapter,
    account_id: UUID,
) -> None:
    protection_exchange.lost_placements = 1

    use_case.execute(command(account_id, BTC))

    [stop] = protection_exchange.placed
    assert protection_exchange.of(address(accesses, account_id), "BTC") == (stop,)
    [recorded] = protections.placed(account_id, "BTC")
    assert recorded.exchange_order_id == protection_exchange.known[stop.client_order_id]


def test_a_take_profit_that_fails_once_is_placed_again_and_the_stop_loss_is_not(
    use_case: ExecuteFlowOrdersUseCase,
    protection_exchange: FakeProtectionExchangeAdapter,
    protections: InMemoryProtectionRepositoryAdapter,
    account_id: UUID,
) -> None:
    defaults = ProtectionRequest(None, None, Decimal(5), Decimal(8))
    protection_exchange.unreached_kinds = [ProtectionKind.TAKE_PROFIT]

    use_case.execute(command(account_id, FlowOpening("BTC", Direction.LONG, Decimal(200), 3, defaults)))

    assert [order.kind for order in protection_exchange.placed] == [
        ProtectionKind.STOP_LOSS,
        ProtectionKind.TAKE_PROFIT,
        ProtectionKind.TAKE_PROFIT,
    ]
    assert [protection.kind for protection in protections.placed(account_id, "BTC")] == [
        ProtectionKind.STOP_LOSS,
        ProtectionKind.TAKE_PROFIT,
    ]


def test_a_protection_the_exchange_stays_unreachable_for_fails_after_six_placements(
    use_case: ExecuteFlowOrdersUseCase,
    protection_exchange: FakeProtectionExchangeAdapter,
    waits: FakePauseAdapter,
    account_id: UUID,
) -> None:
    protection_exchange.unreached_placements = 6

    with pytest.raises(OrderExchangeUnavailableError):
        use_case.execute(command(account_id, BTC))

    assert len({order.client_order_id for order in protection_exchange.placed}) == 1
    assert len(protection_exchange.placed) == 6
    assert waits.pauses == [5.0, 15.0, 30.0, 60.0, 120.0]


def test_a_closing_after_a_refused_stop_loss_is_retried_without_closing_twice(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    protection_exchange: FakeProtectionExchangeAdapter,
    account_id: UUID,
) -> None:
    protection_exchange.rejections[ProtectionKind.STOP_LOSS] = "Invalid trigger price"
    exchange.observers.append(lambda _access, order, _execution: _lose_next_if(exchange, not order.reduce_only))

    outcome = use_case.execute(command(account_id, BTC))

    opening, closing = outcome.orders
    assert [order.reduce_only for order in exchange.sent] == [False, True]
    assert closing.execution == exchange.executions[closing.request.market_order.id]
    assert exchange.positions == {}
    assert [(attempt.asset, attempt.attempt) for attempt in outcome.failed_attempts] == [("BTC", 1)]
    assert opening.execution is not None


def test_a_reading_of_the_position_to_close_after_a_refused_stop_loss_is_read_again(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    protection_exchange: FakeProtectionExchangeAdapter,
    account_id: UUID,
) -> None:
    protection_exchange.rejections[ProtectionKind.STOP_LOSS] = "Invalid trigger price"
    exchange.observers.append(lambda _access, order, _execution: _fail_reading_if(exchange, not order.reduce_only))

    outcome = use_case.execute(command(account_id, BTC))

    assert [order.reduce_only for order in exchange.sent] == [False, True]
    assert [(attempt.asset, attempt.attempt) for attempt in outcome.failed_attempts] == [("BTC", 1)]


def test_a_cancellation_whose_answer_was_lost_is_tried_again_and_goes_through(
    use_case: ExecuteFlowOrdersUseCase,
    accesses: FakeTradingAccessAdapter,
    protection_exchange: FakeProtectionExchangeAdapter,
    protections: InMemoryProtectionRepositoryAdapter,
    account_id: UUID,
) -> None:
    use_case.execute(command(account_id, ETH))
    [stop_id] = [each.order_id for each in protection_exchange.resting[address(accesses, account_id), "ETH"]]
    protection_exchange.lost_cancellations = 1

    outcome = use_case.execute(command(account_id, FlowClosing("ETH")))

    assert protection_exchange.cancelled == [stop_id]
    assert protections.placed(account_id, "ETH") == ()
    assert [(attempt.asset, attempt.attempt) for attempt in outcome.failed_attempts] == [("ETH", 1)]


def test_an_update_whose_new_stop_fails_once_is_placed_once_and_the_previous_cancelled(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    protection_exchange: FakeProtectionExchangeAdapter,
    accesses: FakeTradingAccessAdapter,
    account_id: UUID,
) -> None:
    use_case.execute(command(account_id, ETH))
    protection_exchange.unreached_placements = 1
    protection_exchange.lost_cancellations = 1
    update = FlowUpdate("ETH", ProtectionRequest(Decimal(3900), None, Decimal(5), None), remove_target=False)

    outcome = use_case.execute(command(account_id, update))

    [resting] = protection_exchange.of(address(accesses, account_id), "ETH")
    assert (resting.kind, resting.trigger_price) == (ProtectionKind.STOP_LOSS, Decimal(3900))
    assert len(protection_exchange.cancelled) == 1
    assert [(attempt.asset, attempt.attempt) for attempt in outcome.failed_attempts] == [("ETH", 1), ("ETH", 1)]
    assert len(exchange.sent) == 1


def test_an_update_that_reads_the_position_and_the_market_again_after_a_failure(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    protection_exchange: FakeProtectionExchangeAdapter,
    accesses: FakeTradingAccessAdapter,
    account_id: UUID,
) -> None:
    hold_eth(exchange, accesses, account_id)
    exchange.unreached_readings = 2
    update = FlowUpdate("ETH", ProtectionRequest(Decimal(98), None, Decimal(5), None), remove_target=False)

    outcome = use_case.execute(command(account_id, update))

    assert [order.trigger_price for order in protection_exchange.placed] == [Decimal(98)]
    assert [(attempt.asset, attempt.attempt) for attempt in outcome.failed_attempts] == [("ETH", 1), ("ETH", 2)]


def _lose_next_if(exchange: FakeOrderExchangeAdapter, condition: bool) -> None:
    """After the order that meets the condition the answer of the next execution is lost, once."""
    if condition:
        exchange.lost_answers = 1


def _fail_reading_if(exchange: FakeOrderExchangeAdapter, condition: bool) -> None:
    """After the order that meets the condition the next reading of the exchange fails, once."""
    if condition:
        exchange.unreached_readings = 1


def test_openings_and_closings_are_sent_with_the_market_read_with_its_order_book(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    accesses: FakeTradingAccessAdapter,
    account_id: UUID,
) -> None:
    hold_eth(exchange, accesses, account_id)
    exchange.depths.update(BTC=ORDER_BOOK, ETH=ORDER_BOOK)

    use_case.execute(command(account_id, BTC, FlowClosing("ETH")))

    assert exchange.order_market_readings == ["ETH", "BTC"]
    assert [market.depth for market in exchange.priced_on] == [ORDER_BOOK, ORDER_BOOK]


def at_limit(account_id: UUID, *orders: FlowOrder) -> ExecuteFlowOrdersCommand:
    return ExecuteFlowOrdersCommand(account_id, FLOW_ID, PLANNED_AT, orders, limit_wait_minutes=240)


def test_an_opening_at_limit_waits_on_the_book_without_an_order_at_the_market_and_without_protection(  # noqa: PLR0917
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    protection_exchange: FakeProtectionExchangeAdapter,
    orders: InMemoryOrderRepositoryAdapter,
    waiting: WaitingOrderStore,
    account_id: UUID,
) -> None:
    exchange.depths["BTC"] = ORDER_BOOK

    outcome = use_case.execute(at_limit(account_id, BTC))

    (waiting_order,) = outcome.waiting
    assert outcome.orders == ()
    assert exchange.limit_sent == [waiting_order.order]
    assert (waiting_order.order.price, waiting_order.order.is_buy) == (Decimal(100010), False)
    assert waiting_order.source == OrderSource(OrderOrigin.FLOW, flow=FlowLink(FLOW_ID, PLANNED_AT, "BTC"))
    assert (waiting_order.leverage, waiting_order.protection) == (3, DEFAULT_PROTECTION)
    assert waiting_order.expires_at == PLANNED_AT + timedelta(minutes=240)
    assert exchange.sent == []
    assert orders.orders == []
    assert protection_exchange.placed == []
    assert [order for _, order in waiting.orders] == [waiting_order]


def test_a_closing_at_limit_waits_reduce_only_and_leaves_the_protections_on_the_exchange(  # noqa: PLR0917 - fakes
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    accesses: FakeTradingAccessAdapter,
    protection_exchange: FakeProtectionExchangeAdapter,
    protections: InMemoryProtectionRepositoryAdapter,
    account_id: UUID,
) -> None:
    exchange.depths["ETH"] = MarketDepth(
        bids=(DepthLevel(Decimal(3999), Decimal(5)),), asks=(DepthLevel(Decimal(4001), Decimal(5)),)
    )
    use_case.execute(command(account_id, ETH))

    outcome = use_case.execute(at_limit(account_id, FlowClosing("ETH")))

    (waiting_order,) = outcome.waiting
    held = exchange.positions[address(accesses, account_id), "ETH"]
    assert (waiting_order.order.reduce_only, waiting_order.order.size) == (True, held.size)
    assert (waiting_order.order.price, waiting_order.order.is_buy) == (Decimal(4001), False)
    assert (waiting_order.leverage, waiting_order.protection) == (held.leverage, None)
    assert not waiting_order.closes_part
    assert [order.reduce_only for order in exchange.sent] == [False]
    assert protection_exchange.cancelled == []
    assert len(protections.placed(account_id, "ETH")) == 1


def test_the_closing_of_a_reversal_at_limit_waits_like_any_closing(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    accesses: FakeTradingAccessAdapter,
    account_id: UUID,
) -> None:
    exchange.depths["ETH"] = ORDER_BOOK
    hold_eth(exchange, accesses, account_id)

    outcome = use_case.execute(at_limit(account_id, FlowClosing("ETH", reversing=True)))

    assert [order.order.reduce_only for order in outcome.waiting] == [True]
    assert exchange.sent == []


def test_a_closing_at_limit_without_a_position_puts_nothing_on_the_book(
    use_case: ExecuteFlowOrdersUseCase, exchange: FakeOrderExchangeAdapter, account_id: UUID
) -> None:
    outcome = use_case.execute(at_limit(account_id, FlowClosing("ETH")))

    assert outcome == FlowOrdersOutcome()
    assert exchange.limit_sent == []


def test_an_order_at_limit_the_exchange_refuses_twice_is_a_recorded_refusal_and_the_next_orders_go_on(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    orders: InMemoryOrderRepositoryAdapter,
    account_id: UUID,
) -> None:
    exchange.depths.update({"BTC": ORDER_BOOK, "ETH": ORDER_BOOK})
    crossed = "Post only order would have immediately matched, bbo was 99990@100010. asset=0"
    exchange.limit_rejections = [crossed, crossed]

    outcome = use_case.execute(at_limit(account_id, BTC, ETH))

    (rejected,) = outcome.orders
    assert (rejected.status, rejected.request.market_order.coin) == (OrderStatus.REJECTED, "BTC")
    assert orders.orders == [rejected]
    assert [order.order.coin for order in outcome.waiting] == ["ETH"]
    assert exchange.sent == []


def test_an_update_of_a_flow_at_limit_replaces_the_protection_as_at_the_market(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    accesses: FakeTradingAccessAdapter,
    protection_exchange: FakeProtectionExchangeAdapter,
    account_id: UUID,
) -> None:
    use_case.execute(command(account_id, ETH))
    update = FlowUpdate("ETH", ProtectionRequest(Decimal(3900), None, Decimal(5), None), remove_target=False)

    outcome = use_case.execute(at_limit(account_id, update))

    assert outcome.waiting == ()
    assert exchange.limit_sent == []
    assert [order.trigger_price for order in protection_exchange.of(address(accesses, account_id), "ETH")] == [
        Decimal(3900)
    ]


def test_the_outcomes_joined_keep_the_orders_left_waiting(
    use_case: ExecuteFlowOrdersUseCase, exchange: FakeOrderExchangeAdapter, account_id: UUID
) -> None:
    exchange.depths.update({"BTC": ORDER_BOOK, "ETH": ORDER_BOOK})

    outcome = use_case.execute(at_limit(account_id, BTC, ETH))

    assert [order.order.coin for order in outcome.waiting] == ["BTC", "ETH"]


def test_an_order_at_limit_that_follows_another_waits_until_the_instant_it_is_given(
    use_case: ExecuteFlowOrdersUseCase, exchange: FakeOrderExchangeAdapter, account_id: UUID
) -> None:
    """ADR-ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti: the opening of a reversal expires with its
    closing."""
    exchange.depths["BTC"] = ORDER_BOOK
    expires_at = PLANNED_AT + timedelta(minutes=17)
    command = ExecuteFlowOrdersCommand(account_id, FLOW_ID, PLANNED_AT, (BTC,), 17, expires_at)

    (waiting_order,) = use_case.execute(command).waiting

    assert waiting_order.expires_at == expires_at


# R5.4.1, ADR chiusura-parziale-in-percentuale: a closing of a part of the position.


def test_a_closing_of_a_part_sends_that_part_of_the_position_and_tells_it_partial(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    accesses: FakeTradingAccessAdapter,
    account_id: UUID,
) -> None:
    hold_eth(exchange, accesses, account_id)

    outcome = use_case.execute(command(account_id, FlowClosing("ETH", fraction=Decimal("0.2"))))

    (sent,) = exchange.sent
    assert (sent.size, sent.reduce_only) == (Decimal("0.1"), True)
    assert outcome.partial == frozenset({sent.id})
    assert exchange.positions[address(accesses, account_id), "ETH"].size == Decimal("0.4")


def test_a_closing_of_a_part_that_would_leave_less_than_the_minimum_closes_the_whole_position(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    accesses: FakeTradingAccessAdapter,
    account_id: UUID,
) -> None:
    hold_eth(exchange, accesses, account_id)

    outcome = use_case.execute(command(account_id, FlowClosing("ETH", fraction=Decimal("0.999"))))

    (sent,) = exchange.sent
    assert sent.size == Decimal("0.5")
    assert outcome.partial == frozenset()


def test_an_executed_closing_of_a_part_leaves_the_protections_on_the_position(
    use_case: ExecuteFlowOrdersUseCase,
    protection_exchange: FakeProtectionExchangeAdapter,
    protections: InMemoryProtectionRepositoryAdapter,
    account_id: UUID,
) -> None:
    use_case.execute(command(account_id, replace(ETH, value=Decimal(1000))))

    use_case.execute(command(account_id, FlowClosing("ETH", fraction=Decimal("0.5"))))

    assert protection_exchange.cancelled == []
    assert len(protections.placed(account_id, "ETH")) == 1


def test_a_closing_of_a_part_at_limit_waits_for_that_part_of_the_position(
    use_case: ExecuteFlowOrdersUseCase,
    exchange: FakeOrderExchangeAdapter,
    accesses: FakeTradingAccessAdapter,
    account_id: UUID,
) -> None:
    exchange.depths["ETH"] = ORDER_BOOK
    hold_eth(exchange, accesses, account_id)

    outcome = use_case.execute(at_limit(account_id, FlowClosing("ETH", fraction=Decimal("0.4"))))

    (waiting_order,) = outcome.waiting
    assert (waiting_order.order.reduce_only, waiting_order.order.size) == (True, Decimal("0.2"))
    assert waiting_order.closes_part
