"""R1.5.6: a flow chooses how its openings and closings go to the exchange, at market or at limit with a wait (ADR
esecuzione-a-limite-nella-configurazione-del-flusso), and an order at limit waits on the exchange, remembered by the
platform (ADR ordine-a-limite-in-attesa-registrato-dalla-piattaforma); the steps are shared by every file of the
requirement. The orders left waiting are concluded by the periodic check of the accounts, by the cycles and by the
events of the flow (ADR ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti).
"""

import json
from dataclasses import dataclass, field, replace
from datetime import timedelta
from decimal import Decimal

import pytest
from pytest_bdd import given, parsers, then, when

from autotrading.adapters.inbound.api.flow_state import FlowStateResponse
from autotrading.application.flows.archive_flow import ArchiveFlowCommand
from autotrading.application.flows.change_flow_status import ChangeFlowStatusCommand
from autotrading.application.flows.close_in_emergency import CloseInEmergencyCommand
from autotrading.application.flows.create_flow import ExecutionRequest
from autotrading.application.flows.guard_flow_loss import GuardFlowLossUseCase
from autotrading.application.flows.read_cycle_flow import ReadCycleFlowCommand
from autotrading.application.flows.read_flow_results import ReadFlowResultsCommand
from autotrading.application.flows.reconcile_open_accounts import ReconcileOpenAccountsCommand
from autotrading.application.flows.stop_flow import StopFlowCommand
from autotrading.application.orders.close_position import ClosePositionCommand
from autotrading.domain.flows.closed_position import CloseReason
from autotrading.domain.flows.cycle_record import CycleOutcome
from autotrading.domain.flows.cycle_step import CycleStep
from autotrading.domain.flows.emergency_closing import EmergencyScope
from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.execution_mode import ExecutionMode
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_action import FlowAction
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.ledger import Execution as LedgerExecution
from autotrading.domain.flows.ledger import FlowTotals
from autotrading.domain.flows.trailing_stop import TrailingStop
from autotrading.domain.notifications.chat_id import ChatId
from autotrading.domain.notifications.linked_chat import LinkedChat
from autotrading.domain.notifications.notification import Amount
from autotrading.domain.orders.client_order_id import ClientOrderId
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.execution import Execution
from autotrading.domain.orders.flow_link import FlowLink
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.market_depth import DepthLevel, MarketDepth
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.order import Order, OrderOrigin, OrderSource, OrderStatus
from autotrading.domain.orders.protection_kind import ProtectionKind
from autotrading.domain.orders.protection_order import ProtectionOrder
from autotrading.domain.orders.protection_request import ProtectionRequest
from autotrading.domain.orders.rejection import RejectionReason
from autotrading.domain.orders.trading_access import TradingAccess
from autotrading.domain.orders.waiting_order import WAITING, WaitingOrder
from autotrading.domain.tenancy.user_id import UserId
from tests.fakes.equity_snapshots import InMemoryEquitySnapshotRepositoryAdapter
from tests.fakes.linked_chat_repository import InMemoryLinkedChatRepositoryAdapter
from tests.fakes.order_exchange import LIMIT_FEE, FakeOrderExchangeAdapter
from tests.support.activity import a_fill, an_activity
from tests.support.flow_cycles import FlowCycles, at
from tests.support.flow_steps import provider_key_registered, valid_command
from tests.support.flows import account_id_of, scenario_catalog
from tests.support.lifecycle_steps import *  # noqa: F403 - the steps of the life of a flow, shared by the features
from tests.support.lifecycle_steps import Lifecycle, flow_named, modify, put_in_status
from tests.support.platform import HYPERLIQUID, Platform
from tests.support.steps import quoted
from tests.support.steps_r3_1_2 import Protection, plan_of
from tests.support.steps_r5_5_1 import TrailingStops
from tests.support.steps_r5_5_3 import StopInForce, _position_of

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
def waiting_counts_as_open(platform: Platform, lifecycle: Lifecycle, cycles: LimitCycles) -> None:
    """The state the risk check starts from, read with the order on the book: a cycle of the flow itself concludes its
    waiting orders before it reads anything (ADR ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti).
    """
    (flow,) = cycles.platform.flows.flows
    (waiting,) = cycles.waiting()
    results = platform.use_cases_of(lifecycle.user).read_flow_results.execute(ReadFlowResultsCommand(flow.id.value))
    state = results.state
    assert state.waiting_openings == frozenset({"BTC"})
    assert state.waiting_value == waiting.unfilled_size * waiting.order.price
    assert state.waiting_margin == state.waiting_value / waiting.leverage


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


# The orders at limit concluded (ADR ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti)

# The wait of the orders the scenarios put on the book themselves, the stop and the target of the plan of the agent,
# and a size the exchange would not take alone, worth less than its minimum.
WAIT = timedelta(minutes=240)
PLAN_STOP, PLAN_TARGET = "85000", "99000"
REST_BELOW_MINIMUM = Decimal("0.0001")
# The flow accepts a loss of 5% in a day; it started the day worth its capital and lost 6% of it since.
DAILY_LOSS_PERCENT = Decimal(5)
LOSS = Decimal(60)
POSITION_CLOSED, POSITION_LEFT = "chiusa", "aperta"
# The chat the user of the scenarios linked.
CHAT = ChatId(1560)


@dataclass
class WaitingOrders:
    """The orders at limit of the flow of the scenario still on the book, the account they wait on as the exchange
    shows it, and the checks of the worker that conclude them."""

    cycles: LimitCycles
    lifecycle: Lifecycle
    execution: LimitExecutionSteps
    name: str = "Alfa"
    # The order the scenario follows, the market orders sent before it started, and whether the flow already held.
    followed: WaitingOrder | None = None
    sent_before: int = 0
    held: bool = False
    fate: str = ""

    @property
    def platform(self) -> Platform:
        return self.cycles.platform

    @property
    def exchange(self) -> FakeOrderExchangeAdapter:
        return self.platform.order_exchange

    @property
    def flow(self) -> Flow:
        return flow_named(self.platform, self.lifecycle.user, self.name)

    @property
    def address(self) -> str:
        return self.cycles.trailing.protection.address(self.name)

    @property
    def access(self) -> TradingAccess:
        return TradingAccess(HYPERLIQUID, self.cycles.flow_cycles.credentials_of(self.name).values)

    def watch_account(self) -> None:
        """The account shows every execution at the market price as soon as the exchange did it."""
        self.exchange.observers.append(self._published_at_market)

    def _published_at_market(self, access: TradingAccess, order: MarketOrder, execution: Execution) -> None:  # noqa: ARG002 - one account
        self.publish(order, execution)
        self.show_account()

    def publish(self, order: MarketOrder | LimitOrder, execution: Execution) -> None:
        """What the exchange shows of a closing it executed: its execution, with the client order id of the order."""
        if not order.reduce_only:
            return
        signed = execution.filled_size if order.is_buy else -execution.filled_size
        published = self.platform.activity_reader.executions.setdefault(self.address, [])
        fill = LedgerExecution(
            fill_id=f"{order.id.value}-{len(published)}",
            exchange_order_id=str(order.id.value),
            order_id=order.id.value,
            asset=order.coin,
            size=signed,
            price=execution.average_price,
            fee=execution.fee,
            realized_pnl=execution.realized_pnl,
            start_position=-signed,
            liquidation=False,
            executed_at=self.cycles.flow_cycles.clock.now(),
        )
        published.append(fill)

    def show_account(self) -> None:
        """The position of the flow as the exchange holds it now, shown to the worker and to the API."""
        held = self.position()
        if held is not None:
            self.cycles.trailing.stops.show(self.name, _position_of(held))
            return
        self.platform.activity_reader.activities[self.address] = an_activity()
        self.platform.account_activity.activities[self.flow.assigned_account_id] = an_activity()
        self.platform.ledger.expect(self.flow.id, "BTC", Decimal(0))

    def position(self) -> HeldPosition | None:
        return self.exchange.positions.get((self.address, "BTC"))

    def stop_loss(self) -> ProtectionOrder:
        return self.cycles.trailing.protection.protection(self.name, "BTC", ProtectionKind.STOP_LOSS)

    def at_limit(self) -> None:
        set_mode(self.platform, self.lifecycle, self.name, ExecutionMode.LIMIT)
        if "BTC" not in self.exchange.depths:
            assert self.execution.book is not None
            self.cycles.show_book(self.execution.book)

    def put_opening(self, size: Decimal, stop: Decimal | None = None) -> WaitingOrder:
        """An opening long of the size, put on the book at the best price to buy at as a cycle of the flow leaves it."""
        assert self.execution.book is not None
        self.at_limit()
        now = self.cycles.flow_cycles.clock.now()
        source = OrderSource(OrderOrigin.FLOW, flow=FlowLink(self.flow.id.value, now, "BTC"))
        limit = LimitOrder("BTC", Direction.LONG, size, self.execution.book.bid)
        protection = ProtectionRequest(stop, None, self.flow.configuration.protection_defaults.stop_loss_percent, None)
        order = WaitingOrder(self.flow.assigned_account_id, source, LEVERAGE, limit, now + WAIT, protection)
        self.platform.waiting_orders.orders.append((self.flow.tenant_id, order))
        self.exchange.resting[order.id] = limit
        self.exchange.limit_sent.append(limit)
        return self.follow(order)

    def follow(self, order: WaitingOrder) -> WaitingOrder:
        self.followed = order
        self.sent_before = len(self.exchange.sent)
        return order

    def the_order(self) -> WaitingOrder:
        assert self.followed is not None
        return self.followed

    def decide(self, decision: dict[str, object]) -> None:
        """A cycle of the flow whose agent decides so, at the next instant of the scenario."""
        flow_cycles = self.cycles.flow_cycles
        flow_cycles.model.text = json.dumps({"decisioni": [decision]})
        self.next_cycle()
        flow_cycles.model.text = NO_DECISIONS

    def next_cycle(self) -> None:
        self.show_account()
        clock = next(self.cycles.trailing.cycles) if self.held else self.cycles.clocks.pop(0)
        self.cycles.flow_cycles.run(self.name, clock)

    def hold_long(self, size: Decimal | None = None) -> None:
        """A long the flow opened at the market price, with its stop loss on the exchange, before it went at limit."""
        assert self.exchange.depths.pop("BTC")
        self.cycles.trailing.open(self.name, "long", "BTC", "90005")
        self.held = True
        if size is not None:
            self.cycles.trailing.resize(self.name, "BTC", size)
        self.at_limit()

    def close_at_limit(self) -> WaitingOrder:
        self.at_limit()
        self.sent_before = len(self.exchange.sent)
        self.decide({"asset": "BTC", "azione": "chiudi", "confidenza": 70, "ragionamento": "obiettivo raggiunto"})
        (closing,) = self.cycles.waiting()
        return self.follow(closing)

    def reverse_at_limit(self) -> WaitingOrder:
        self.at_limit()
        self.sent_before = len(self.exchange.sent)
        decision: dict[str, object] = {
            "asset": "BTC",
            "azione": "inverti",
            "direzione": None,
            "quota": QUOTA,
            "leva": LEVERAGE,
            "obiettivo": None,
            "stop": None,
            "invalidazione": None,
            "togli_obiettivo": False,
            "confidenza": 70,
            "ragionamento": "la direzione cambia",
        }
        self.decide(decision)
        (closing,) = self.cycles.waiting()
        return self.follow(closing)

    def executed(self, size: Decimal) -> None:
        """The exchange executes the order up to the size, and the next check of the worker finds it."""
        self.take(size)
        self.check()

    def take(self, size: Decimal) -> None:
        """Someone takes the order on the book up to the size: the exchange shows what was taken now."""
        order = self.the_order().order
        before = self.exchange.executions.get(order.id)
        self.exchange.fill_limit(order, size, self.access)
        taken = size if before is None else size - before.filled_size
        self.publish(order, replace(self.exchange.executions[order.id], filled_size=taken))

    def check(self) -> None:
        """The periodic check of the accounts of the worker: the waiting orders first, then the reconciliation."""
        self.show_account()
        self.cycles.flow_cycles.open_accounts_of(self.flow.tenant_id).execute(ReconcileOpenAccountsCommand())

    def wait_passes(self) -> None:
        self.cycles.flow_cycles.clock.current = self.the_order().expires_at + timedelta(minutes=1)
        self.check()

    def sent_to_market(self) -> list[MarketOrder]:
        """The orders at the market price sent since the scenario started following its order."""
        return self.exchange.sent[self.sent_before :]

    def recorded(self, order_id: ClientOrderId) -> Order:
        (order,) = [
            order for orders in self.platform.orders.values() for order in orders.orders if order.id == order_id
        ]
        return order

    def openings_told(self) -> list[str]:
        """The notifications of an opening the chat of the user received."""
        return [text for text in self.platform.messenger.received_by(self.chat()) if "posizione aperta" in text]

    def chat(self) -> ChatId:
        """The chat the user linked: the notifications of the flow reach it."""
        tenant_id = self.flow.tenant_id
        chats = InMemoryLinkedChatRepositoryAdapter(self.platform.chats, tenant_id)
        linked = chats.get()
        if linked is None:
            linked = LinkedChat(tenant_id, CHAT)
            chats.link(linked)
        return linked.chat_id

    def lose_beyond_daily_limit(self) -> None:
        """The flow accepts a loss of 5% in a day, started the day worth its capital and is worth 6% less now."""
        flow_cycles, flow = self.cycles.flow_cycles, self.flow
        flow_cycles.reconfigure(
            self.name, lambda configuration: replace(configuration, max_daily_loss_percent=DAILY_LOSS_PERCENT)
        )
        capital = flow.configuration.allocated_capital
        assert capital is not None
        midnight = flow_cycles.clock.now().replace(hour=0, minute=0)
        snapshot = EquitySnapshot(flow.id.value, midnight, capital, Decimal(0), Decimal(0), Decimal(0), Decimal(0))
        InMemoryEquitySnapshotRepositoryAdapter(flow_cycles.equity_snapshots, flow.tenant_id).record(snapshot)
        totals = self.platform.ledger.totals
        totals[flow.id] = replace(totals.get(flow.id, FlowTotals(flow.id)), realized_pnl=-LOSS)

    def suspend_for_loss(self) -> None:
        """The guard of the losses of a cycle, as the worker composes it, on the flow with its order still on the book:
        a cycle concludes the waiting orders of its flow when it starts, so the guard meets one only if that left it.
        """
        self.lose_beyond_daily_limit()
        self.show_account()
        flow_cycles, flow = self.cycles.flow_cycles, self.flow
        ports = flow_cycles.ports_of(flow.tenant_id)
        guard = GuardFlowLossUseCase(
            ports.openings_suspensions,
            ports.loss_references,
            ports.openings_suspended_notice,
            flow_cycles.clock,
            ports.waiting_orders,
        )
        command = ReadCycleFlowCommand(flow.id, flow_cycles.anchor_of(flow), reconciled=False)
        assert guard.execute(ports.read_cycle_flow.execute(command)) is not None


@pytest.fixture
def waiting_orders(cycles: LimitCycles, lifecycle: Lifecycle, execution: LimitExecutionSteps) -> WaitingOrders:
    orders = WaitingOrders(cycles, lifecycle, execution)
    orders.watch_account()
    return orders


@given(
    parsers.re(
        r'^che "(?P<name>[^"]+)" ha un\'apertura long di (?P<size>[\d,]+) BTC in attesa'
        r"(?: con stop a (?P<stop>\d+) USDC| mai eseguita)?$"
    )
)
def opening_of_size_waiting(waiting_orders: WaitingOrders, name: str, size: str, stop: str | None) -> None:
    waiting_orders.name = name
    waiting_orders.chat()
    waiting_orders.put_opening(_decimal(size), None if stop is None else Decimal(stop))


@given(quoted('che "{name}" ha un\'apertura long di BTC in attesa'))
def opening_with_plan_waiting(waiting_orders: WaitingOrders, name: str) -> None:
    """A cycle of the flow at limit whose agent opens with the stop and the target of its plan."""
    waiting_orders.name = name
    waiting_orders.chat()
    waiting_orders.at_limit()
    waiting_orders.cycles.trailing.protection.open(name, "long", "BTC", plan_of(PLAN_TARGET, PLAN_STOP))
    (order,) = waiting_orders.cycles.waiting()
    waiting_orders.follow(order)


@given(quoted('che "{name}" ha un\'apertura di BTC in attesa'))
def opening_waiting(waiting_orders: WaitingOrders, name: str) -> None:
    waiting_orders.name = name
    waiting_orders.at_limit()
    waiting_orders.cycles.approve_opening(name, "long", "BTC")
    (order,) = waiting_orders.cycles.waiting()
    waiting_orders.follow(order)


@given(quoted('che "{name}" ha un\'apertura di BTC in attesa eseguita in parte'))
def opening_waiting_partly_executed(waiting_orders: WaitingOrders, name: str) -> None:
    opening_waiting(waiting_orders, name)
    order = waiting_orders.the_order().order
    waiting_orders.executed(order.size - REST_BELOW_MINIMUM * 10)
    held = waiting_orders.position()
    assert held is not None
    assert 0 < held.size < order.size
    assert waiting_orders.stop_loss()


@given(quoted("che l'exchange ne ha eseguito {size} BTC"))
def exchange_executed_part(waiting_orders: WaitingOrders, size: str) -> None:
    waiting_orders.executed(_decimal(size))


@given(quoted("che \"{name}\" ha un'apertura long in attesa il cui resto vale meno del minimo dell'exchange"))
def opening_with_rest_below_minimum(waiting_orders: WaitingOrders, name: str) -> None:
    waiting_orders.name = name
    order = waiting_orders.put_opening(Decimal("0.002"))
    waiting_orders.executed(order.order.size - REST_BELOW_MINIMUM)
    assert waiting_orders.exchange.markets["BTC"].below_minimum(REST_BELOW_MINIMUM)


@given(quoted('che "{name}" ha esecuzione "{mode}" e un long di {size} BTC con stop loss sull\'exchange'))
def flow_at_limit_holding_size(waiting_orders: WaitingOrders, name: str, mode: str, size: str) -> None:
    assert mode_of(mode) is ExecutionMode.LIMIT
    waiting_orders.name = name
    waiting_orders.hold_long(_decimal(size))
    assert waiting_orders.stop_loss()


@given(
    parsers.re(
        r'^che "(?P<name>[^"]+)" ha una chiusura di un long di (?:(?P<size>[\d,]+) )?BTC in attesa'
        r"(?:, eseguita per (?P<filled>[\d,]+) BTC)?$"
    )
)
def closing_waiting(waiting_orders: WaitingOrders, name: str, size: str | None, filled: str | None) -> None:
    waiting_orders.name = name
    waiting_orders.hold_long(None if size is None else _decimal(size))
    closing = waiting_orders.close_at_limit()
    assert not closing.is_opening
    if filled is not None:
        waiting_orders.executed(_decimal(filled))


@given(
    parsers.re(
        r'^che "(?P<name>[^"]+)" ha un\'apertura long di (?P<size>[\d,]+) BTC conclusa con (?P<limit>[\d,]+) BTC a '
        r"limite e (?P<market>[\d,]+) BTC a mercato$"
    )
)
def opening_in_two_parts(waiting_orders: WaitingOrders, name: str, *, size: str, limit: str, market: str) -> None:
    assert _decimal(limit) + _decimal(market) == _decimal(size)
    waiting_orders.name = name
    waiting_orders.chat()
    waiting_orders.put_opening(_decimal(size))
    waiting_orders.take(_decimal(limit))


@when("l'exchange esegue l'ordine per intero")
@when("l'exchange esegue il resto dell'ordine")
def exchange_executes_whole(waiting_orders: WaitingOrders) -> None:
    waiting_orders.executed(waiting_orders.the_order().order.size)


@when(quoted("l'exchange esegue {size} BTC dell'ordine"))
def exchange_executes_size(waiting_orders: WaitingOrders, size: str) -> None:
    waiting_orders.executed(_decimal(size))


@when("passa il tempo di attesa")
@when("l'ordine si conclude")
def wait_passes(waiting_orders: WaitingOrders) -> None:
    waiting_orders.wait_passes()


@when(quoted('un ciclo di "{name}" approva la chiusura di BTC'))
def cycle_approves_closing(waiting_orders: WaitingOrders, name: str) -> None:
    waiting_orders.name = name
    waiting_orders.close_at_limit()


@when(quoted('un ciclo di "{name}" approva l\'inversione di BTC'))
def cycle_approves_reversal(waiting_orders: WaitingOrders, name: str) -> None:
    waiting_orders.name = name
    waiting_orders.held = True
    waiting_orders.reverse_at_limit()


@when("lo stop loss della posizione la chiude per intero")
def stop_loss_closes_position(waiting_orders: WaitingOrders) -> None:
    platform, address = waiting_orders.platform, waiting_orders.address
    held = platform.order_exchange.positions.pop((address, "BTC"))
    executed = platform.protection_exchange.execute(address, "BTC", ProtectionKind.STOP_LOSS)
    pnl = (executed.trigger_price - held.entry_price) * held.size
    now = waiting_orders.cycles.flow_cycles.clock.now()
    fill = a_fill("BTC", executed.client_order_id.value, realized_pnl=pnl, executed_at=now, fill_id="stop")
    platform.activity_reader.executions.setdefault(address, []).append(fill)
    waiting_orders.check()


@when(quoted('parte un ciclo di "{name}", pianificato o a richiesta'))
def cycle_starts(waiting_orders: WaitingOrders, name: str) -> None:
    waiting_orders.name = name
    waiting_orders.next_cycle()


@when(quoted('"{user}" ferma il flusso'))
def user_stops_flow(waiting_orders: WaitingOrders, user: str) -> None:
    flow = waiting_orders.flow
    waiting_orders.platform.use_cases_of(user).stop_flow.execute(StopFlowCommand(flow.id, UserId(f"oid-{user}")))
    waiting_orders.fate = POSITION_CLOSED


@when(quoted('"{user}" mette in pausa il flusso'))
def user_pauses_flow(waiting_orders: WaitingOrders, user: str) -> None:
    command = ChangeFlowStatusCommand(waiting_orders.flow.id, FlowAction.PAUSE)
    waiting_orders.platform.use_cases_of(user).change_flow_status.execute(command)
    waiting_orders.fate = POSITION_LEFT


@when(quoted('"{user}" archivia il flusso'))
def user_archives_flow(waiting_orders: WaitingOrders, user: str) -> None:
    # Only a stopped flow is archived: this one stopped while its order could not be taken off the book.
    flows = waiting_orders.platform.flows.flows
    index = flows.index(waiting_orders.flow)
    flows[index] = replace(flows[index], status=FlowStatus.STOPPED)
    waiting_orders.platform.use_cases_of(user).archive_flow.execute(ArchiveFlowCommand(waiting_orders.flow.id))
    waiting_orders.fate = POSITION_LEFT


@when(quoted('"{user}" chiude a mano la posizione di BTC'))
def user_closes_by_hand(waiting_orders: WaitingOrders, user: str) -> None:
    command = ClosePositionCommand(waiting_orders.flow.assigned_account_id, "BTC", UserId(f"oid-{user}"))
    waiting_orders.platform.use_cases_of(user).close_position.execute(command)
    waiting_orders.fate = POSITION_CLOSED


@when("scatta la chiusura di emergenza del conto")
def emergency_closing_of_account(waiting_orders: WaitingOrders) -> None:
    user = waiting_orders.lifecycle.user
    scope = EmergencyScope(account_id=waiting_orders.flow.assigned_account_id)
    command = CloseInEmergencyCommand(scope, UserId(f"oid-{user}"))
    waiting_orders.platform.use_cases_of(user).close_in_emergency.execute(command)
    waiting_orders.fate = POSITION_CLOSED


@when("le aperture del flusso sono sospese per perdita")
def openings_suspended_for_loss(waiting_orders: WaitingOrders) -> None:
    waiting_orders.suspend_for_loss()
    results = waiting_orders.platform.use_cases_of(waiting_orders.lifecycle.user).read_flow_results
    assert results.execute(ReadFlowResultsCommand(waiting_orders.flow.id.value)).openings_suspension is not None
    waiting_orders.fate = POSITION_LEFT


@then("l'ordine è registrato con prezzo, quantità e commissioni letti dall'exchange")
def order_recorded_as_read(waiting_orders: WaitingOrders) -> None:
    order = waiting_orders.the_order()
    read = waiting_orders.exchange.executions[order.id]
    recorded = waiting_orders.recorded(order.id)
    assert recorded.status is OrderStatus.FILLED
    assert recorded.execution == read
    assert (read.average_price, read.filled_size, read.fee) == (order.order.price, order.order.size, LIMIT_FEE)
    assert waiting_orders.cycles.waiting() == []


@then("la posizione porta stop loss e take profit del piano sulla quantità eseguita")
def protected_with_plan(waiting_orders: WaitingOrders) -> None:
    protection = waiting_orders.cycles.trailing.protection
    placed = {order.kind: order.trigger_price for order in protection.protections(waiting_orders.name, "BTC")}
    assert placed == {
        ProtectionKind.STOP_LOSS: Decimal(PLAN_STOP),
        ProtectionKind.TAKE_PROFIT: Decimal(PLAN_TARGET),
    }
    held = waiting_orders.position()
    assert held is not None
    assert held.size == waiting_orders.the_order().order.size


@then(quoted('"{user}" riceve la notifica dell\'apertura'))
def opening_told(waiting_orders: WaitingOrders, user: str) -> None:
    assert waiting_orders.lifecycle.user == user
    (text,) = waiting_orders.openings_told()
    assert "Asset: BTC" in text


@then(quoted("la posizione porta uno stop loss a {price} USDC su {size} BTC"))
def stop_loss_on_size(waiting_orders: WaitingOrders, price: str, size: str) -> None:
    assert waiting_orders.stop_loss().trigger_price == Decimal(price)
    held = waiting_orders.position()
    assert held is not None
    assert held.size == _decimal(size)
    assert len(waiting_orders.cycles.waiting()) == 1


@then(quoted("lo stop loss copre {size} BTC"))
def stop_loss_covers_size(waiting_orders: WaitingOrders, size: str) -> None:
    """The stop loss of the exchange closes the whole position, whatever it grew to: one only, on the size held."""
    assert waiting_orders.stop_loss()
    held = waiting_orders.position()
    assert held is not None
    assert held.size == _decimal(size)


@then("lo stop loss copre l'intera posizione")
def stop_loss_covers_position(waiting_orders: WaitingOrders) -> None:
    stop_loss_covers_size(waiting_orders, str(waiting_orders.the_order().order.size))


@then("l'ordine a limite è annullato")
def limit_order_cancelled(waiting_orders: WaitingOrders) -> None:
    order = waiting_orders.the_order()
    assert waiting_orders.exchange.limit_cancelled == [order.id]
    assert order.id not in waiting_orders.exchange.resting
    assert waiting_orders.cycles.waiting() == []


@then(quoted("un ordine a mercato compra {size} BTC"))
def market_order_buys(waiting_orders: WaitingOrders, size: str) -> None:
    (sent,) = waiting_orders.sent_to_market()
    assert (sent.coin, sent.is_buy, sent.size, sent.reduce_only) == ("BTC", True, _decimal(size), False)


@then("nessun ordine a mercato è inviato")
def no_market_order(waiting_orders: WaitingOrders) -> None:
    assert waiting_orders.sent_to_market() == []


@then("la posizione resta della quantità eseguita")
def position_of_executed_size(waiting_orders: WaitingOrders) -> None:
    held = waiting_orders.position()
    assert held is not None
    assert held.size == waiting_orders.the_order().order.size - REST_BELOW_MINIMUM
    assert waiting_orders.stop_loss()


@then(
    parsers.re(
        r"^sull'exchange c'è un ordine di vendita a limite di (?P<size>[\d,]+) BTC al prezzo (?P<price>\d+) USDC che "
        r"può solo ridurre la posizione$"
    )
)
def reducing_limit_order_on_exchange(waiting_orders: WaitingOrders, size: str, price: str) -> None:
    (order,) = waiting_orders.exchange.resting.values()
    assert (order.coin, order.is_buy, order.size, order.price) == ("BTC", False, _decimal(size), Decimal(price))
    assert order.reduce_only
    assert waiting_orders.sent_to_market() == []


@then("lo stop loss resta sull'exchange finché la posizione non è chiusa per intero")
def stop_loss_stays(waiting_orders: WaitingOrders) -> None:
    order = waiting_orders.the_order()
    assert waiting_orders.stop_loss()
    waiting_orders.executed(order.order.size / 2)
    assert waiting_orders.stop_loss()
    assert len(waiting_orders.cycles.waiting()) == 1


@then("la chiusura è registrata con l'esito letto dall'exchange")
def closing_recorded_as_read(waiting_orders: WaitingOrders) -> None:
    order = waiting_orders.the_order()
    read = waiting_orders.exchange.executions[order.id]
    recorded = waiting_orders.recorded(order.id)
    assert (recorded.status, recorded.execution) == (OrderStatus.FILLED, read)
    (closed,) = waiting_orders.platform.closed_positions.positions
    assert (closed.asset, closed.reason, closed.closing.price) == ("BTC", CloseReason.AGENT, order.order.price)
    assert waiting_orders.position() is None


@then("nessuna protezione resta sull'exchange")
def no_protection_left_on_exchange(waiting_orders: WaitingOrders) -> None:
    assert waiting_orders.cycles.trailing.protection.protections(waiting_orders.name, "BTC") == ()


@then("un ordine a mercato chiude il resto della posizione, qualunque sia il suo valore")
def market_order_closes_rest(waiting_orders: WaitingOrders) -> None:
    order = waiting_orders.the_order()
    rest = order.order.size - waiting_orders.exchange.executions[order.id].filled_size
    (sent,) = waiting_orders.sent_to_market()
    assert (sent.coin, sent.is_buy, sent.size, sent.reduce_only) == ("BTC", False, rest, True)
    assert waiting_orders.position() is None
    (closed,) = waiting_orders.platform.closed_positions.positions
    assert (closed.asset, closed.reason) == ("BTC", CloseReason.AGENT)


@then("la chiusura è registrata come chiusura per stop loss")
def closing_recorded_as_stop_loss(waiting_orders: WaitingOrders) -> None:
    (closed,) = waiting_orders.platform.closed_positions.positions
    assert (closed.asset, closed.reason) == ("BTC", CloseReason.STOP_LOSS)
    assert waiting_orders.sent_to_market() == []


@then("la chiusura del long è messa a limite")
def closing_of_long_at_limit(waiting_orders: WaitingOrders) -> None:
    closing = waiting_orders.the_order()
    assert list(waiting_orders.exchange.resting.values()) == [closing.order]
    assert (closing.order.is_buy, closing.order.reduce_only, closing.is_opening) == (False, True, False)
    assert waiting_orders.sent_to_market() == []


@then("l'apertura dello short è messa a limite solo quando la chiusura è eseguita per intero")
def short_opening_after_closing(waiting_orders: WaitingOrders) -> None:
    (closing,) = waiting_orders.cycles.waiting()
    following = closing.following
    assert following is not None
    assert (following.asset, following.direction) == ("BTC", Direction.SHORT)
    waiting_orders.executed(closing.order.size / 2)
    assert list(waiting_orders.exchange.resting.values()) == [closing.order]

    waiting_orders.executed(closing.order.size)

    (opening,) = waiting_orders.cycles.waiting()
    assert list(waiting_orders.exchange.resting.values()) == [opening.order]
    assert (opening.order.is_buy, opening.order.reduce_only, opening.is_opening) == (False, False, True)
    assert waiting_orders.sent_to_market() == []


@then("l'apertura scade allo stesso momento della chiusura")
def opening_expires_with_closing(waiting_orders: WaitingOrders) -> None:
    (opening,) = waiting_orders.cycles.waiting()
    assert opening.expires_at == waiting_orders.the_order().expires_at


@then("se alla scadenza la chiusura non è completa, il resto si chiude a mercato e lo short si apre a mercato")
def incomplete_reversal_goes_to_market() -> None:
    """The same reversal on a platform of its own, where nobody takes the closing before its wait ends."""
    platform, lifecycle, execution = Platform(), Lifecycle(), LimitExecutionSteps()
    platform.model_catalog = scenario_catalog()
    flow_cycles = FlowCycles(platform)
    cycles = LimitCycles(flow_cycles, TrailingStops(StopInForce(Protection(flow_cycles))))
    orders = WaitingOrders(cycles, lifecycle, execution)
    orders.watch_account()
    active_flow(platform, lifecycle, cycles, "anna", orders.name, minutes="1440", capital="1000", stop="10")
    best_prices(execution, cycles, "BTC", "90000", "90010")
    flow_at_limit_holding(platform, lifecycle, cycles, orders.name, ExecutionMode.LIMIT.label)
    cycle_approves_reversal(orders, orders.name)
    closing, held = orders.the_order(), orders.position()
    assert held is not None

    orders.wait_passes()

    close, open_short = orders.sent_to_market()
    assert orders.exchange.limit_cancelled == [closing.id]
    assert (close.is_buy, close.size, close.reduce_only) == (False, held.size, True)
    assert (open_short.is_buy, open_short.reduce_only) == (False, False)
    short = orders.position()
    assert short is not None
    assert short.direction is Direction.SHORT
    assert orders.cycles.waiting() == []


@then(quoted('prima della raccolta dei dati ogni ordine in attesa di "{name}" è concluso come alla scadenza'))
def concluded_before_the_data(waiting_orders: WaitingOrders, name: str) -> None:
    order = waiting_orders.the_order()
    assert waiting_orders.name == name
    assert waiting_orders.exchange.limit_cancelled == [order.id]
    (sent,) = waiting_orders.sent_to_market()
    assert (sent.is_buy, sent.size, sent.reduce_only) == (True, order.order.size, False)
    assert waiting_orders.cycles.waiting() == []
    assert waiting_orders.recorded(sent.id).status is OrderStatus.FILLED


@then("l'agente decide su posizioni senza ordini in attesa")
def agent_decides_without_waiting_orders(waiting_orders: WaitingOrders) -> None:
    """The agent finds the position the order concluded at the market left, and nothing still on the book."""
    record = waiting_orders.cycles.flow_cycles.last_record(waiting_orders.name)
    assert record.outcome is CycleOutcome.COMPLETED, record
    state = waiting_orders.cycles.flow_cycles.context()["stato_del_flusso"]
    assert isinstance(state, dict)
    assert [held["asset"] for held in state["posizioni_aperte"]] == ["BTC"]
    assert waiting_orders.exchange.resting == {}


@then("l'ordine a limite è annullato senza ordine a mercato per il resto")
def cancelled_without_market_order(waiting_orders: WaitingOrders) -> None:
    order = waiting_orders.the_order()
    assert waiting_orders.exchange.limit_cancelled == [order.id]
    assert waiting_orders.cycles.waiting() == []
    assert [sent for sent in waiting_orders.sent_to_market() if not sent.reduce_only] == []
    assert waiting_orders.recorded(order.id).status is OrderStatus.PARTIALLY_FILLED


@then("la parte eseguita segue la sorte delle posizioni del flusso in quell'evento")
def executed_part_follows_positions(waiting_orders: WaitingOrders) -> None:
    held = waiting_orders.position()
    if waiting_orders.fate == POSITION_CLOSED:
        assert held is None
        (closing,) = waiting_orders.sent_to_market()
        assert closing.reduce_only
        return
    assert waiting_orders.fate == POSITION_LEFT
    assert held is not None
    assert held.size == waiting_orders.exchange.executions[waiting_orders.the_order().id].filled_size
    assert waiting_orders.stop_loss()
    assert waiting_orders.sent_to_market() == []


@then("la notifica dell'apertura riporta il prezzo medio, la quantità eseguita a limite e quella a mercato")
def opening_told_with_its_shares(waiting_orders: WaitingOrders) -> None:
    order = waiting_orders.the_order()
    at_limit = waiting_orders.exchange.executions[order.id]
    (at_market,) = [waiting_orders.exchange.executions[sent.id] for sent in waiting_orders.sent_to_market()]
    whole = at_limit.joined_with(at_market)
    (text,) = waiting_orders.openings_told()
    lines = text.splitlines()
    assert f"Prezzo medio: {Amount(whole.average_price, 'USDC')}" in lines
    assert "Eseguito a limite: 0,001" in lines
    assert "Eseguito a mercato: 0,001" in lines


def _decimal(text: str) -> Decimal:
    return Decimal(text.replace(",", "."))
