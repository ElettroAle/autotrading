"""What an order of a flow leaves behind: a refusal or an opening told, a closing recorded (R1.7.2, R1.8.2)."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from autotrading.application.orders.follow_flow_orders import (
    FlowOrderFollowers,
    FollowFlowOrdersCommand,
    FollowFlowOrdersUseCase,
)
from autotrading.domain.orders.client_order_id import ClientOrderId
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.execution import Execution
from autotrading.domain.orders.execution_shares import ExecutionShares
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.order import Order, OrderOrigin, OrderRequest, OrderSource
from autotrading.domain.orders.slippage import Slippage
from tests.support.orders import EXECUTION, a_rejected_order, a_request

ACCOUNT = uuid4()
FLOW = uuid4()
CYCLE = datetime(2026, 11, 13, 9, tzinfo=UTC)


class RecordedEvents:
    def __init__(self) -> None:
        self.events: list[tuple[object, ...]] = []


class Rejections:
    def __init__(self, recorded: RecordedEvents) -> None:
        self._recorded = recorded

    def execute(self, flow_id: UUID, flow_name: str, message: str) -> None:
        self._recorded.events.append(("rifiutato", flow_id, flow_name, message))


class Openings:
    def __init__(self, recorded: RecordedEvents) -> None:
        self._recorded = recorded

    def execute(  # noqa: PLR0917 - the signature of the port
        self,
        flow_id: UUID,
        flow_name: str,
        asset: str,
        direction: str,
        leverage: int,
        value: Decimal,
        shares: tuple[Decimal, Decimal, Decimal] | None = None,
    ) -> None:
        told = () if shares is None else (shares,)
        self._recorded.events.append(("aperto", flow_id, flow_name, asset, direction, leverage, value, *told))


class Closings:
    def __init__(self, recorded: RecordedEvents) -> None:
        self._recorded = recorded

    def execute(
        self,
        flow_id: UUID,
        cycle: datetime,
        asset: str,
        fill: Execution,
        *,
        unprotected: bool,
        reversing: bool,
        shares: tuple[Decimal, Decimal, Decimal] | None = None,
        universe_exit: bool = False,
    ) -> None:
        event = ("chiuso senza stop loss",) if unprotected else ("chiuso per invertire",) if reversing else ("chiuso",)
        event = ("uscito dall'universo",) if universe_exit else event
        told = () if shares is None else (shares,)
        self._recorded.events.append((*event, flow_id, cycle, asset, fill, *told))


def follow(
    *orders: Order, unprotected: frozenset[ClientOrderId] = frozenset(), reversals: frozenset[str] = frozenset()
) -> list[tuple[object, ...]]:
    recorded = RecordedEvents()
    followers = FlowOrderFollowers(Rejections(recorded), Openings(recorded), Closings(recorded))
    command = FollowFlowOrdersCommand(FLOW, "Trend BTC", CYCLE, orders, unprotected, reversals)
    FollowFlowOrdersUseCase(followers).execute(command)
    return recorded.events


def a_closing() -> Order:
    market_order = MarketOrder("ETH", Direction.LONG, Decimal("0.5"), Slippage.default(), reduce_only=True)
    return Order.executed(OrderRequest(ACCOUNT, OrderSource(OrderOrigin.FLOW), 3, market_order), EXECUTION)


def test_a_refused_order_is_told_with_the_message_of_the_exchange() -> None:
    assert follow(a_rejected_order(ACCOUNT)) == [
        ("rifiutato", FLOW, "Trend BTC", "Insufficient margin to place order. asset=0")
    ]


def test_an_order_without_outcome_tells_nothing() -> None:
    assert follow(Order.unknown(a_request(ACCOUNT))) == []


def test_an_executed_opening_is_told_with_direction_leverage_and_the_value_it_put_on_the_market() -> None:
    opening = Order.executed(a_request(ACCOUNT), EXECUTION)

    assert follow(opening) == [("aperto", FLOW, "Trend BTC", "BTC", "long", 2, EXECUTION.value)]


def test_an_executed_closing_is_recorded_for_the_flow_and_cycle_with_its_execution() -> None:
    assert follow(a_closing()) == [("chiuso", FLOW, CYCLE, "ETH", EXECUTION)]


def test_a_closing_for_a_refused_stop_loss_is_recorded_as_such() -> None:
    closing = a_closing()

    assert follow(closing, unprotected=frozenset({closing.id})) == [
        ("chiuso senza stop loss", FLOW, CYCLE, "ETH", EXECUTION)
    ]


def test_a_closing_that_reverses_the_position_is_recorded_as_such() -> None:
    assert follow(a_closing(), reversals=frozenset({"ETH"})) == [
        ("chiuso per invertire", FLOW, CYCLE, "ETH", EXECUTION)
    ]


def test_a_reversal_on_another_asset_leaves_the_closing_as_it_is() -> None:
    assert follow(a_closing(), reversals=frozenset({"BTC"})) == [("chiuso", FLOW, CYCLE, "ETH", EXECUTION)]


def test_a_closing_of_a_part_of_the_position_leaves_the_position_out_of_the_history() -> None:
    # R5.4.1: the position stays open with its plan; the PnL of the part reaches the flow through its ledger.
    closing = a_closing()
    recorded = RecordedEvents()
    followers = FlowOrderFollowers(Rejections(recorded), Openings(recorded), Closings(recorded))
    command = FollowFlowOrdersCommand(FLOW, "Trend BTC", CYCLE, (closing,), partial=frozenset({closing.id}))

    FollowFlowOrdersUseCase(followers).execute(command)

    assert recorded.events == []


def test_every_order_is_followed_in_the_order_sent() -> None:
    events = follow(a_closing(), a_rejected_order(ACCOUNT))

    assert [event[0] for event in events] == ["chiuso", "rifiutato"]


SHARES = ExecutionShares(Decimal(90050), Decimal("0.001"), Decimal("0.001"))


def test_an_order_sent_at_limit_is_told_with_how_it_was_executed() -> None:
    """ADR-ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti."""
    recorded = RecordedEvents()
    followers = FlowOrderFollowers(Rejections(recorded), Openings(recorded), Closings(recorded))
    opening, closing = Order.executed(a_request(ACCOUNT), EXECUTION), a_closing()
    command = FollowFlowOrdersCommand(
        FLOW, "Trend BTC", CYCLE, (opening, closing), shares={opening.id: SHARES, closing.id: SHARES}
    )

    FollowFlowOrdersUseCase(followers).execute(command)

    assert [event[-1] for event in recorded.events] == [SHARES.parts(), SHARES.parts()]


def test_a_closing_of_an_asset_that_left_the_universe_is_recorded_as_such() -> None:
    # R7.2.4: the closing of an asset out of the automatic universe of the flow has its own reason.
    recorded = RecordedEvents()
    followers = FlowOrderFollowers(Rejections(recorded), Openings(recorded), Closings(recorded))
    command = FollowFlowOrdersCommand(FLOW, "Trend BTC", CYCLE, (a_closing(),), universe_exits=frozenset({"ETH"}))

    FollowFlowOrdersUseCase(followers).execute(command)

    assert recorded.events == [("uscito dall'universo", FLOW, CYCLE, "ETH", EXECUTION)]
