"""R1.5.6: a flow chooses how its openings and closings go to the exchange, at market or at limit with a wait (ADR
esecuzione-a-limite-nella-configurazione-del-flusso), and an order at limit waits on the exchange, remembered by the
platform (ADR ordine-a-limite-in-attesa-registrato-dalla-piattaforma); the steps are shared by every file of the
requirement.
"""

import json
from dataclasses import dataclass, field, replace
from datetime import timedelta
from decimal import Decimal

import pytest
from pytest_bdd import given, parsers, then, when

from autotrading.adapters.inbound.api.flow_state import FlowStateResponse
from autotrading.application.flows.create_flow import ExecutionRequest
from autotrading.application.flows.read_flow_results import ReadFlowResultsCommand
from autotrading.domain.flows.closed_position import CloseReason
from autotrading.domain.flows.cycle_record import CycleOutcome
from autotrading.domain.flows.cycle_step import CycleStep
from autotrading.domain.flows.execution_mode import ExecutionMode
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.trailing_stop import TrailingStop
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.flow_link import FlowLink
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.market_depth import DepthLevel, MarketDepth
from autotrading.domain.orders.order import OrderOrigin, OrderSource, OrderStatus
from autotrading.domain.orders.protection_kind import ProtectionKind
from autotrading.domain.orders.rejection import RejectionReason
from autotrading.domain.orders.waiting_order import WAITING, WaitingOrder
from tests.support.activity import a_fill, an_activity
from tests.support.flow_cycles import FlowCycles, at
from tests.support.flow_steps import provider_key_registered, valid_command
from tests.support.flows import account_id_of, scenario_catalog
from tests.support.lifecycle_steps import *  # noqa: F403 - the steps of the life of a flow, shared by the features
from tests.support.lifecycle_steps import Lifecycle, flow_named, modify, put_in_status
from tests.support.platform import Platform
from tests.support.steps import quoted
from tests.support.steps_r3_1_2 import Protection
from tests.support.steps_r5_5_1 import TrailingStops
from tests.support.steps_r5_5_3 import StopInForce

# The flows a scenario adds beside the one of the background: each on an account of its own, so the capital and the
# asset of the first stay taken.
OTHER_ACCOUNT = "test-2"
NEW_FLOW = "Gamma"


@dataclass(frozen=True, slots=True)
class BestPrices:
    """The best price of each side of the book of an asset, as the background gives it."""

    asset: str
    bid: Decimal
    ask: Decimal

    def depth(self, shift: Decimal = Decimal(0)) -> MarketDepth:
        """The book with one level a side; shifted, where it stands after it moved."""
        size = Decimal(1)
        return MarketDepth(bids=(DepthLevel(self.bid + shift, size),), asks=(DepthLevel(self.ask + shift, size),))


@dataclass
class LimitExecutionSteps:
    """The book of the background, the flow the scenario created and the state of a flow as it was read."""

    book: BestPrices | None = None
    created: Flow | None = None
    state: FlowStateResponse | None = None


# What the agent asks of the capital of the flow of the background and the leverage it asks it with: a margin of 100
# USDC and a value of 200 USDC on a capital of 1000.
QUOTA = 0.1
LEVERAGE = 2
NO_DECISIONS = '{"decisioni": []}'
# How the exchange refuses an order that only adds liquidity when its price would match at once.
WOULD_CROSS = "Post only order would have immediately matched, bbo was 89990@90000. asset=0"
# How far the book of the scenario moves between the reading of the price and the sending of the order.
BOOK_MOVE = Decimal(-10)
# The stop that follows the price of the scenario of the protections, and the price the market rises to.
TRAILING_DISTANCE = Decimal(2)
RISEN_PRICE = "95000"


@dataclass
class LimitCycles:
    """The cycles of the worker on the platform of the scenario: what its agent decides, and the exchange it meets."""

    flow_cycles: FlowCycles
    trailing: TrailingStops
    clocks: list[str] = field(default_factory=lambda: ["10:15", "10:30", "10:45", "11:00"])

    @property
    def platform(self) -> Platform:
        return self.flow_cycles.platform

    def show_book(self, book: BestPrices) -> None:
        exchange = self.platform.order_exchange
        exchange.depths[book.asset] = book.depth()
        middle = (book.bid + book.ask) / 2
        exchange.markets[book.asset] = replace(exchange.markets[book.asset], mid_price=middle)
        self.flow_cycles.limits.set(book.asset, market_price=middle)

    def approve_opening(self, name: str, side: str, asset: str) -> None:
        """A cycle of the flow whose agent opens on the asset, within its limits: the risk check approves."""
        decision = {
            "asset": asset,
            "azione": "apri",
            "direzione": side,
            "quota": QUOTA,
            "leva": LEVERAGE,
            "obiettivo": None,
            "stop": None,
            "invalidazione": None,
            "confidenza": 70,
            "ragionamento": "rottura della resistenza",
        }
        self.flow_cycles.model.text = json.dumps({"decisioni": [decision]})
        self.flow_cycles.run(name, self.clocks.pop(0))
        self.flow_cycles.model.text = NO_DECISIONS

    def waiting(self) -> list[WaitingOrder]:
        return [order for _, order in self.platform.waiting_orders.orders]

    def executions(self, name: str) -> list[dict[str, object]]:
        """What the last cycle of the flow recorded of the execution of its orders."""
        record = self.flow_cycles.last_record(name)
        assert record.outcome is CycleOutcome.COMPLETED, record
        document = record.document(CycleStep.ORDER_EXECUTION)
        assert document is not None
        recorded = document["risultato"]
        assert isinstance(recorded, list)
        return recorded

    def risk_notes(self, name: str) -> str:
        document = self.flow_cycles.last_record(name).document(CycleStep.RISK_CHECK)
        return json.dumps(document, ensure_ascii=False)


@pytest.fixture
def platform() -> Platform:
    platform = Platform()
    platform.model_catalog = scenario_catalog()
    return platform


@pytest.fixture
def execution() -> LimitExecutionSteps:
    return LimitExecutionSteps()


@pytest.fixture
def cycles(platform: Platform) -> LimitCycles:
    # The cycles run on the platform of the scenario: what the user configured is what the worker finds.
    flow_cycles = FlowCycles(platform)
    return LimitCycles(flow_cycles, TrailingStops(StopInForce(Protection(flow_cycles))))


def mode_of(label: str) -> ExecutionMode:
    """The execution the scenarios name with the words of the user."""
    (mode,) = [mode for mode in ExecutionMode if mode.label == label]
    return mode


def create_flow(platform: Platform, user: str, name: str, **parts: object) -> Flow:
    # Every flow needs a model, and a model is usable only with the key of its provider (R1.4.1).
    if not platform.use_cases_of(user).list_provider_keys.execute():
        provider_key_registered(platform, user, "openrouter")
    command = replace(valid_command(platform, user, name), **parts)  # type: ignore[arg-type]  # each step names its parts
    return platform.use_cases_of(user).create_flow.execute(command)


@given(
    quoted(
        'che "{user}" ha un flusso "{name}" attivo con ciclo di {minutes} minuti, capitale {capital} USDC e stop '
        "predefinito {stop}%"
    )
)
def active_flow(
    platform: Platform,
    lifecycle: Lifecycle,
    cycles: LimitCycles,
    user: str,
    name: str,
    *,
    minutes: str,
    capital: str,
    stop: str,
) -> None:
    lifecycle.user = user
    # The account is registered as the worker knows it: its cycles reach the exchange with these credentials.
    cycles.flow_cycles.account_of(user)
    create_flow(
        platform,
        user,
        name,
        cycle_minutes=int(minutes),
        allocated_capital=Decimal(capital),
        default_stop_loss_percent=Decimal(stop),
    )
    put_in_status(platform, user, name, FlowStatus.ACTIVE)


@given(
    quoted(
        "che il miglior prezzo in acquisto di {asset} è {bid} USDC e il miglior prezzo in vendita è {ask} USDC",
    )
)
def best_prices(execution: LimitExecutionSteps, cycles: LimitCycles, asset: str, bid: str, ask: str) -> None:
    execution.book = BestPrices(asset, Decimal(bid), Decimal(ask))
    cycles.show_book(execution.book)


@given(quoted('che "{user}" ha un flusso "{name}" con ciclo di {minutes} minuti'))
def flow_with_cycle(platform: Platform, user: str, name: str, minutes: str) -> None:
    account_id = account_id_of(platform, user, OTHER_ACCOUNT)
    create_flow(platform, user, name, account_id=account_id, cycle_minutes=int(minutes))


@given(quoted('che "{name}" ha esecuzione "{mode}" con tempo di attesa {minutes} minuti'))
def flow_with_execution(platform: Platform, lifecycle: Lifecycle, name: str, mode: str, minutes: str) -> None:
    modify(platform, lifecycle, lifecycle.user, name, execution=ExecutionRequest(mode_of(mode), int(minutes)))
    configuration = flow_named(platform, lifecycle.user, name).configuration
    assert (configuration.execution, configuration.limit_wait_minutes) == (mode_of(mode), int(minutes))


@when(quoted('"{user}" crea un flusso senza indicare l\'esecuzione'))
def create_without_execution(platform: Platform, execution: LimitExecutionSteps, user: str) -> None:
    account_id = account_id_of(platform, user, OTHER_ACCOUNT)
    execution.created = create_flow(platform, user, NEW_FLOW, account_id=account_id)


@when(quoted('"{user}" imposta l\'esecuzione di "{name}" a "{mode}" senza indicare il tempo di attesa'))
def set_execution(platform: Platform, lifecycle: Lifecycle, user: str, name: str, mode: str) -> None:
    modify(platform, lifecycle, user, name, execution=ExecutionRequest(mode_of(mode)))


@when(quoted('"{user}" imposta l\'esecuzione di "{name}" a "{mode}" con tempo di attesa {minutes} minuti'))
def set_execution_with_wait(
    platform: Platform, lifecycle: Lifecycle, user: str, name: str, *, mode: str, minutes: str
) -> None:
    modify(platform, lifecycle, user, name, execution=ExecutionRequest(mode_of(mode), int(minutes)))


@when(quoted('"{user}" porta il ciclo di "{name}" a {minutes} minuti senza cambiare il tempo di attesa'))
def shorten_cycle(platform: Platform, lifecycle: Lifecycle, user: str, name: str, minutes: str) -> None:
    modify(platform, lifecycle, user, name, cycle_minutes=int(minutes))


@then(quoted('l\'esecuzione del flusso è "{mode}"'))
def execution_of_created(execution: LimitExecutionSteps, mode: str) -> None:
    assert execution.created is not None
    assert execution.created.configuration.execution.label == mode


@then("il tempo di attesa non ha valore")
def no_wait(execution: LimitExecutionSteps) -> None:
    assert execution.created is not None
    assert execution.created.configuration.limit_wait_minutes is None


@then(quoted('il tempo di attesa di "{name}" è {minutes} minuti'))
def wait_of(platform: Platform, lifecycle: Lifecycle, name: str, minutes: str) -> None:
    assert lifecycle.error is None
    assert flow_named(platform, lifecycle.user, name).configuration.limit_wait_minutes == int(minutes)


# The orders at limit waiting on the exchange (ADR ordine-a-limite-in-attesa-registrato-dalla-piattaforma)


def set_mode(platform: Platform, lifecycle: Lifecycle, name: str, mode: ExecutionMode) -> None:
    """The execution of the flow, with the default wait at limit; a flow already on it stays as it is."""
    if flow_named(platform, lifecycle.user, name).configuration.execution is not mode:
        modify(platform, lifecycle, lifecycle.user, name, execution=ExecutionRequest(mode))
    assert lifecycle.error is None
    assert flow_named(platform, lifecycle.user, name).configuration.execution is mode


@given(quoted('che "{name}" ha esecuzione "{mode}"'))
def flow_with_mode(platform: Platform, lifecycle: Lifecycle, name: str, mode: str) -> None:
    set_mode(platform, lifecycle, name, mode_of(mode))


@given(quoted('che "{name}" ha esecuzione "{mode}" e un long di BTC'))
def flow_at_limit_holding(platform: Platform, lifecycle: Lifecycle, cycles: LimitCycles, name: str, mode: str) -> None:
    # The position was opened before the flow went at limit: an opening at limit would still be waiting.
    assert cycles.platform.order_exchange.depths.pop("BTC")
    cycles.trailing.open(name, "long", "BTC", "90005")
    set_mode(platform, lifecycle, name, mode_of(mode))
    cycles.trailing.follow(name, TrailingStop(TRAILING_DISTANCE))


@given("che il libro si sposta tra la lettura e l'invio")
def book_moves(execution: LimitExecutionSteps, cycles: LimitCycles) -> None:
    assert execution.book is not None
    exchange = cycles.platform.order_exchange
    exchange.moved_depths[execution.book.asset] = [execution.book.depth(BOOK_MOVE)]
    exchange.limit_rejections += [WOULD_CROSS, WOULD_CROSS]


@given(quoted('che "{name}" ha un\'apertura in attesa con margine {margin} USDC, mai eseguita'))
def waiting_opening_with_margin(
    platform: Platform, lifecycle: Lifecycle, cycles: LimitCycles, name: str, margin: str
) -> None:
    set_mode(platform, lifecycle, name, ExecutionMode.LIMIT)
    cycles.approve_opening(name, "long", "BTC")
    (waiting,) = cycles.waiting()
    committed = waiting.unfilled_size * waiting.order.price / waiting.leverage
    # The size is rounded to what the exchange accepts: the margin is the one asked within a cent.
    assert abs(committed - Decimal(margin)) < Decimal("0.5"), committed
    assert waiting.filled_size == 0


@given(
    parsers.re(
        r'^che "(?P<name>[^"]+)" ha un\'apertura long di (?P<size>[\d,]+) (?P<asset>[A-Z]+) in attesa a '
        r"(?P<price>\d+) USDC, eseguita per (?P<filled>[\d,]+) (?P=asset)$"
    )
)
def waiting_opening_partly_filled(
    platform: Platform,
    lifecycle: Lifecycle,
    cycles: LimitCycles,
    name: str,
    *,
    size: str,
    asset: str,
    price: str,
    filled: str,
) -> None:
    flow = flow_named(platform, lifecycle.user, name)
    now = cycles.flow_cycles.clock.now()
    source = OrderSource(OrderOrigin.FLOW, flow=FlowLink(flow.id.value, now, asset))
    order = LimitOrder(asset, Direction.LONG, _decimal(size), Decimal(price))
    waiting = WaitingOrder(
        flow.assigned_account_id, source, LEVERAGE, order, now + timedelta(minutes=240), filled_size=_decimal(filled)
    )
    platform.waiting_orders.orders.append((flow.tenant_id, waiting))


@when(
    parsers.re(
        r'^un ciclo di "(?P<name>[^"]+)" approva un\'apertura (?P<side>long|short) di (?P<asset>[A-Z]+)'
        r"(?: di (?P<value>\d+) USDC di valore)?$"
    )
)
def cycle_approves_opening(cycles: LimitCycles, name: str, side: str, asset: str, value: str | None) -> None:
    capital = cycles.flow_cycles.flow(name).configuration.allocated_capital
    assert capital is not None
    assert value is None or Decimal(value) == capital * Decimal(str(QUOTA)) * LEVERAGE
    cycles.approve_opening(name, side, asset)


@when("l'exchange rifiuta l'ordine a limite")
def exchange_refuses_limit_order(lifecycle: Lifecycle, cycles: LimitCycles) -> None:
    (flow,) = [flow.name.value for flow in cycles.platform.flows.flows]
    cycles.approve_opening(flow, "long", "BTC")
    assert lifecycle.error is None


@when("lo stop che segue il prezzo decide di chiudere la posizione")
def trailing_stop_closes(cycles: LimitCycles) -> None:
    (name,) = [flow.name.value for flow in cycles.platform.flows.flows]
    trailing, platform = cycles.trailing, cycles.platform
    trailing.check_at(name, "BTC", RISEN_PRICE)
    address = trailing.protection.address(name)
    held = platform.order_exchange.positions.pop((address, "BTC"))
    executed = platform.protection_exchange.execute(address, "BTC", ProtectionKind.STOP_LOSS)
    assert executed.trigger_price == Decimal(RISEN_PRICE) * (1 - TRAILING_DISTANCE / 100)
    platform.activity_reader.activities[address] = an_activity()
    pnl = (executed.trigger_price - held.entry_price) * held.size
    fill = a_fill("BTC", executed.client_order_id.value, realized_pnl=pnl, executed_at=at("10:40"), fill_id="stop")
    platform.activity_reader.executions.setdefault(address, []).append(fill)
    trailing.next_cycle(name)


@when(quoted('si legge lo stato di "{name}"'))
def state_is_read(platform: Platform, lifecycle: Lifecycle, execution: LimitExecutionSteps, name: str) -> None:
    read_state(platform, lifecycle, execution, lifecycle.user, name)


@when(quoted('"{user}" legge lo stato di "{name}"'))
def read_state(platform: Platform, lifecycle: Lifecycle, execution: LimitExecutionSteps, user: str, name: str) -> None:
    lifecycle.user = user
    command = ReadFlowResultsCommand(flow_named(platform, user, name).id.value)
    execution.state = FlowStateResponse.of(platform.use_cases_of(user).read_flow_results.execute(command))


@then(
    parsers.re(
        r"^sull'exchange c'è un ordine di (?P<side>acquisto|vendita) a limite di (?P<asset>[A-Z]+) al prezzo "
        r"(?P<price>\d+) USDC$"
    )
)
def limit_order_on_exchange(cycles: LimitCycles, side: str, asset: str, price: str) -> None:
    (order,) = cycles.platform.order_exchange.resting.values()
    assert (order.coin, order.price, order.is_buy) == (asset, Decimal(price), side == "acquisto")
    # The size is the value asked at the price of the order, rounded to what the exchange accepts.
    assert abs(order.value - Decimal(200)) < Decimal(1), order.value
    assert not order.reduce_only


@then("l'ordine accetta l'esecuzione solo da chi offre liquidità")
def only_adds_liquidity(cycles: LimitCycles) -> None:
    """The order went to the exchange only as one that adds liquidity, and nothing went at the market price."""
    exchange = cycles.platform.order_exchange
    assert exchange.limit_sent == list(exchange.resting.values())
    assert exchange.sent == []
    assert cycles.platform.protection_exchange.placed == []


@then(quoted("il ciclo termina con l'ordine \"{status}\" e la scadenza a {minutes} minuti dall'invio"))
def cycle_ends_waiting(cycles: LimitCycles, status: str, minutes: str) -> None:
    (flow,) = [flow.name.value for flow in cycles.platform.flows.flows]
    (waiting,) = cycles.waiting()
    sent_at = cycles.flow_cycles.clock.now()
    assert waiting.expires_at == sent_at + timedelta(minutes=int(minutes))
    (recorded,) = cycles.executions(flow)
    assert status == WAITING
    assert (recorded["stato"], recorded["expires_at"]) == (status, waiting.expires_at.isoformat())
    assert recorded["order"]["price"] == str(waiting.order.price)  # type: ignore[index]  # the document of the order


@then("l'ordine è rimesso una volta al miglior prezzo del proprio lato riletto")
def placed_again_once(execution: LimitExecutionSteps, cycles: LimitCycles) -> None:
    assert execution.book is not None
    first, second = cycles.platform.order_exchange.limit_sent
    assert (first.price, second.price) == (execution.book.bid, execution.book.bid + BOOK_MOVE)
    assert first.id != second.id


@then("un secondo rifiuto è registrato come esito dell'ordine, senza ordine a mercato")
def second_refusal_recorded(cycles: LimitCycles) -> None:
    platform = cycles.platform
    (recorded,) = [order for orders in platform.orders.values() for order in orders.orders]
    assert recorded.status is OrderStatus.REJECTED
    assert recorded.rejection is not None
    assert recorded.rejection.reason is RejectionReason.WOULD_CROSS_BOOK
    assert recorded.request.limit_price == cycles.platform.order_exchange.limit_sent[-1].price
    assert platform.order_exchange.sent == []
    assert platform.order_exchange.resting == {}
    assert cycles.waiting() == []


@then(quoted("la liquidità disponibile è {amount} USDC"))
def available_liquidity(execution: LimitExecutionSteps, amount: str) -> None:
    assert execution.state is not None
    # The margin is the one of the size the exchange accepts, within a cent of the one asked.
    assert abs(Decimal(execution.state.available_liquidity) - Decimal(amount)) < Decimal("0.5"), execution.state


@then("i limiti di esposizione del flusso contano l'apertura in attesa come una posizione aperta")
def waiting_counts_as_open(lifecycle: Lifecycle, cycles: LimitCycles) -> None:
    (flow,) = [flow.name.value for flow in cycles.platform.flows.flows]
    sent_before = list(cycles.platform.order_exchange.limit_sent)

    cycles.approve_opening(flow, "long", "BTC")

    assert lifecycle.error is None
    assert "apertura in attesa su BTC" in cycles.risk_notes(flow)
    assert cycles.platform.order_exchange.limit_sent == sent_before
    assert len(cycles.waiting()) == 1


@then(
    "lo stato elenca l'ordine in attesa con asset, lato, apertura o chiusura, prezzo, quantità, quantità eseguita e "
    "scadenza"
)
def state_lists_waiting_order(execution: LimitExecutionSteps, cycles: LimitCycles) -> None:
    assert execution.state is not None
    (listed,) = execution.state.waiting_orders
    (waiting,) = cycles.waiting()
    assert listed.model_dump() == {
        "asset": "BTC",
        "side": "acquisto",
        "kind": "apertura",
        "price": "90000",
        "size": "0.002",
        "filled_size": "0.001",
        "expires_at": waiting.expires_at,
    }


@then("la posizione è chiusa a mercato")
def closed_at_market(cycles: LimitCycles) -> None:
    """The stop of the exchange closed it at the market price: no order at limit was ever put for it."""
    platform = cycles.platform
    (closed,) = platform.closed_positions.positions
    assert (closed.asset, closed.reason) == ("BTC", CloseReason.STOP_LOSS)
    assert platform.order_exchange.limit_sent == []
    assert cycles.waiting() == []


@then("l'ordine è inviato a mercato ed eseguito dentro il ciclo")
def sent_at_market(cycles: LimitCycles) -> None:
    platform = cycles.platform
    (sent,) = platform.order_exchange.sent
    (recorded,) = [order for orders in platform.orders.values() for order in orders.orders]
    assert (recorded.id, recorded.status, recorded.request.limit_price) == (sent.id, OrderStatus.FILLED, None)
    assert platform.order_exchange.limit_sent == []
    assert cycles.waiting() == []


def _decimal(text: str) -> Decimal:
    return Decimal(text.replace(",", "."))
