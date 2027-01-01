"""R1.1.10, the quotas of the flows on a shared asset (ADR quote-dei-flussi-su-un-asset-condiviso).

The flows send their orders with the order use case of the platform to an exchange that keeps one net position for the
account, and read their state with the use case of the flows context: the quotas in between are the production ones.
A closing is sent here as an order of the size of the quota the platform reads: the closings of a cycle that send it
are of the orders of a flow on a shared asset.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from autotrading.application.flows.change_flow_status import ChangeFlowStatusCommand
from autotrading.application.flows.ports import OpenPositionRecords
from autotrading.application.flows.read_flow_state import ReadFlowStateCommand, ReadFlowStateUseCase
from autotrading.application.flows.record_account_executions import (
    RecordAccountExecutionsCommand,
    RecordAccountExecutionsUseCase,
)
from autotrading.application.orders.open_position import OpenPositionCommand, OpenPositionUseCase
from autotrading.domain.flows.account_activity import AccountPosition
from autotrading.domain.flows.cycle_step import CycleStep
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_action import FlowAction
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.flow_state import FlowState
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.ledger import Execution, ExecutionKind, FundingPayment, LedgerEntry
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.notifications.alert import AlertKind
from autotrading.domain.orders import execution as orders_execution
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.order import OrderOrigin, OrderSource
from autotrading.domain.orders.protection_kind import ProtectionKind
from autotrading.domain.orders.slippage import Slippage
from autotrading.domain.orders.trading_access import TradingAccess
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.account_activity import FakeAccountActivityAdapter
from tests.fakes.exit_plan_repository import ExitPlanStore, InMemoryExitPlanRepositoryAdapter
from tests.fakes.flow_ledger import InMemoryFlowLedgerAdapter
from tests.fakes.flow_protection_levels import InMemoryFlowProtectionLevelsAdapter
from tests.fakes.flow_repository import FlowStore, InMemoryFlowRepositoryAdapter
from tests.fakes.flow_waiting_orders import InMemoryFlowWaitingOrdersAdapter
from tests.fakes.order_exchange import FakeOrderExchangeAdapter
from tests.fakes.order_repository import InMemoryOrderRepositoryAdapter
from tests.fakes.platform_orders import InMemoryPlatformOrdersAdapter
from tests.fakes.protection_repository import ProtectionStore
from tests.fakes.trading_access import FakeTradingAccessAdapter
from tests.fakes.waiting_orders import WaitingOrderStore
from tests.fakes.watched_positions import InMemoryWatchedPositionsAdapter, WatchedPositionStore
from tests.support.activity import READ_AT, a_position, account_readings, an_activity
from tests.support.closings import closing_readings
from tests.support.exchange_connections import connection_of
from tests.support.flow_cycles import FlowCycles
from tests.support.flows import a_configuration, a_flow, scenario_catalog
from tests.support.lifecycle_steps import Lifecycle, add_flow
from tests.support.platform import STARTED_AT, Platform
from tests.support.quota_stops import QuotaStops
from tests.support.shared_positions import SharedPositions
from tests.support.trading import HYPERLIQUID, new_access

scenarios(
    "E1-flussi-autonomi/F1.1-flussi-di-trading/R1.1.10-piu-flussi-sullo-stesso-asset/worker/R1.1.10-piu-flussi-sullo-stesso-asset.feature"
)

TENANT = TenantId(uuid4())
CAPITAL = Decimal(1000)
# The price of the orders whose step names none.
LAST_NAMED_PRICE = Decimal(110)
OPENING = {
    "azione": "apri",
    "direzione": "long",
    "quota": 0.5,
    "leva": 2,
    "obiettivo": None,
    "stop": None,
    "invalidazione": None,
    "confidenza": 70,
    "ragionamento": "rottura della resistenza",
}


def amount(text: str) -> Decimal:
    return Decimal(text.replace(",", "."))


def number(name: str) -> str:
    return rf"(?P<{name}>\d+(?:,\d+)?)"


def signed(direction: Direction, size: Decimal) -> Decimal:
    return size if direction is Direction.LONG else -size


@dataclass
class SharedAccount:
    """One account with two flows on SOL: the orders move its net position, as on the exchange."""

    account_id: UUID = field(default_factory=uuid4)
    store: FlowStore = field(default_factory=FlowStore)
    exchange: FakeOrderExchangeAdapter = field(default_factory=FakeOrderExchangeAdapter)
    activity: FakeAccountActivityAdapter = field(default_factory=FakeAccountActivityAdapter)
    platform_orders: InMemoryPlatformOrdersAdapter = field(default_factory=InMemoryPlatformOrdersAdapter)
    ledger: InMemoryFlowLedgerAdapter = field(default_factory=InMemoryFlowLedgerAdapter)
    net: Decimal = Decimal(0)
    entry: Decimal = Decimal(0)
    funding_per_unit: Decimal = Decimal(0)
    sender: UUID | None = None
    fills: int = 0

    def __post_init__(self) -> None:
        accesses = FakeTradingAccessAdapter()
        accesses.accesses[self.account_id] = new_access()
        self.exchange.price_impact = Decimal(1)
        self.exchange.observers.append(self._executed)
        self.activity.activities[self.account_id] = an_activity()
        flows = InMemoryFlowRepositoryAdapter(self.store, TENANT)
        self.open = OpenPositionUseCase(
            accesses.use_case,
            {HYPERLIQUID: connection_of(self.exchange)},
            InMemoryOrderRepositoryAdapter(),
            Slippage.percent(Decimal(2)),
        )
        self.record = RecordAccountExecutionsUseCase(
            flows, self.activity, self.platform_orders, self.ledger, self.activity
        )
        self.read_state = ReadFlowStateUseCase(
            flows,
            account_readings(self.activity),
            self.ledger,
            OpenPositionRecords(
                InMemoryExitPlanRepositoryAdapter(ExitPlanStore(), TENANT),
                InMemoryFlowProtectionLevelsAdapter(ProtectionStore(), TENANT),
                InMemoryWatchedPositionsAdapter(WatchedPositionStore(), FlowStore(), TENANT),
                InMemoryFlowWaitingOrdersAdapter(WaitingOrderStore(), TENANT),
            ),
            closing_readings(TENANT),
        )

    def add_flow(self, name: str, asset: str) -> None:
        configuration = a_configuration(assets=(asset,), allocated_capital=CAPITAL)
        self.store.flows.append(
            a_flow(TENANT, name=name, status=FlowStatus.ACTIVE, account_id=self.account_id, configuration=configuration)
        )

    def flow(self, name: str) -> Flow:
        (flow,) = (flow for flow in self.store.flows if flow.name.value == name)
        return flow

    def state(self, name: str) -> FlowState:
        return self.read_state.execute(ReadFlowStateCommand(self.flow(name).id))

    def position(self, name: str) -> AccountPosition:
        (position,) = self.state(name).positions
        return position

    def send(self, name: str, direction: Direction, size: Decimal, price: Decimal) -> None:
        """An order of the flow at the price, then the cycle records what the exchange executed."""
        self.exchange.markets["SOL"] = Market("SOL", 20, 2, price, Decimal(10))
        self.sender = self.flow(name).id.value
        source = OrderSource(OrderOrigin.FLOW)
        self.open.execute(OpenPositionCommand(self.account_id, "SOL", direction, 1, size * price, source))
        self.record.execute(RecordAccountExecutionsCommand(self.account_id))

    def pay_funding(self) -> Decimal:
        payment = -self.net * self.funding_per_unit
        paid_at = READ_AT + timedelta(hours=1)
        self.activity.funding.setdefault(self.account_id, []).append(FundingPayment("SOL", payment, paid_at))
        self.record.execute(RecordAccountExecutionsCommand(self.account_id))
        return payment

    def _executed(self, _access: TradingAccess, order: MarketOrder, execution: orders_execution.Execution) -> None:
        size = signed(order.direction, execution.filled_size)
        start, price = self.net, execution.average_price
        closed = min(abs(start), abs(size)) if start * size < 0 else Decimal(0)
        realized = closed * (price - self.entry) * (1 if start > 0 else -1)
        self.net = start + size
        if start * size >= 0:
            self.entry = (start * self.entry + size * price) / self.net
        elif start * self.net < 0:
            self.entry = price
        self.fills += 1
        self.platform_orders.add(order.id.value, self.account_id, self._flow_of_sender(), leverage=1)
        self.activity.executions.setdefault(self.account_id, []).append(
            Execution(
                str(self.fills),
                str(self.fills),
                order.id.value,
                "SOL",
                size,
                price,
                execution.fee,
                realized,
                start,
                liquidation=False,
                executed_at=READ_AT + timedelta(minutes=self.fills),
            )
        )
        self._show(price)

    def _flow_of_sender(self) -> FlowId:
        (flow,) = (flow for flow in self.store.flows if flow.id.value == self.sender)
        return flow.id

    def _show(self, mark: Decimal) -> None:
        side = TradeSide.LONG if self.net > 0 else TradeSide.SHORT
        positions = (
            AccountPosition("SOL", side, abs(self.net), abs(self.net) * mark, Decimal(0), 1, self.entry, mark),
        )
        # Without a position the reading of the account brings the market price of the quotas.
        shown = an_activity(positions=positions) if self.net else replace(an_activity(), marks={"SOL": mark})
        self.activity.activities[self.account_id] = shown


@pytest.fixture
def bench() -> SharedAccount:
    return SharedAccount()


@pytest.fixture
def net_of(bench: SharedAccount) -> Callable[[], Decimal]:
    """The one position of the exchange, signed, of the account the scenario moves."""
    return lambda: bench.net


@given(parsers.re(r'^i flussi "(?P<first>\w+)" e "(?P<second>\w+)" sullo stesso conto con l\'asset "(?P<asset>\w+)"$'))
def two_flows(bench: SharedAccount, first: str, second: str, asset: str) -> None:
    bench.add_flow(first, asset)
    bench.add_flow(second, asset)


@given(parsers.re(rf'^"(?P<name>\w+)" con una quota al rialzo di {number("size")} SOL entrata a {number("price")}$'))
def long_quota(bench: SharedAccount, name: str, size: str, price: str) -> None:
    bench.send(name, Direction.LONG, amount(size), amount(price))


@given(parsers.re(rf'^"(?P<name>\w+)" con una quota al ribasso di {number("size")} SOL entrata a {number("price")}$'))
def short_quota_at(bench: SharedAccount, name: str, size: str, price: str) -> None:
    bench.send(name, Direction.SHORT, amount(size), amount(price))


@given(parsers.re(rf'^"(?P<name>\w+)" con una quota al ribasso di {number("size")} SOL$'))
def short_quota(bench: SharedAccount, name: str, size: str) -> None:
    bench.send(name, Direction.SHORT, amount(size), LAST_NAMED_PRICE)


@when(parsers.re(rf'^"(?P<name>\w+)" apre al rialzo {number("size")} SOL a {number("price")}$'))
def opens_long(bench: SharedAccount, name: str, size: str, price: str) -> None:
    bench.send(name, Direction.LONG, amount(size), amount(price))


@when(parsers.re(rf'^"(?P<name>\w+)" apre al ribasso {number("size")} SOL a {number("price")}$'))
def opens_short_at(bench: SharedAccount, name: str, size: str, price: str) -> None:
    bench.send(name, Direction.SHORT, amount(size), amount(price))


@when(parsers.re(rf'^"(?P<name>\w+)" apre al ribasso {number("size")} SOL$'))
def opens_short(bench: SharedAccount, name: str, size: str) -> None:
    bench.send(name, Direction.SHORT, amount(size), LAST_NAMED_PRICE)


@when(parsers.re(rf'^"(?P<name>\w+)" chiude la sua quota a {number("price")}$'))
def closes_quota(bench: SharedAccount, name: str, price: str) -> None:
    held = bench.position(name)
    opposite = Direction.SHORT if held.side is TradeSide.LONG else Direction.LONG
    bench.send(name, opposite, held.size, amount(price))


@then(parsers.re(rf"^la posizione sull'exchange è al rialzo di {number('size')} SOL$"))
def exchange_long(net_of: Callable[[], Decimal], size: str) -> None:
    assert net_of() == amount(size)


@then(parsers.re(rf"^la posizione sull'exchange è al ribasso di {number('size')} SOL$"))
def exchange_short(net_of: Callable[[], Decimal], size: str) -> None:
    assert net_of() == -amount(size)


@then(
    parsers.re(
        rf'^"(?P<first>\w+)" vede {number("size")} SOL entrati a {number("price")} '
        rf'e "(?P<second>\w+)" {number("other_size")} SOL entrati a {number("other_price")}$'
    )
)
def each_sees_its_entry(  # noqa: PLR0917 - the values the step names
    bench: SharedAccount, first: str, size: str, price: str, second: str, other_size: str, other_price: str
) -> None:
    seen = [(bench.position(name).size, bench.position(name).entry_price) for name in (first, second)]
    assert seen == [(amount(size), amount(price)), (amount(other_size), amount(other_price))]


@then(parsers.re(rf"^la piattaforma vende {number('size')} SOL$"))
def platform_sells(bench: SharedAccount, size: str) -> None:
    order = bench.exchange.sent[-1]
    assert (order.direction, order.size, order.reduce_only) == (Direction.SHORT, amount(size), False)


@then(
    parsers.re(
        rf'^"(?P<first>\w+)" vede la sua quota al rialzo di {number("size")} SOL e '
        rf'"(?P<second>\w+)" la sua al ribasso di {number("other_size")} SOL$'
    )
)
def each_sees_its_side(bench: SharedAccount, first: str, size: str, second: str, other_size: str) -> None:
    seen = [(bench.position(name).side, bench.position(name).size) for name in (first, second)]
    assert seen == [(TradeSide.LONG, amount(size)), (TradeSide.SHORT, amount(other_size))]


@then(parsers.re(r'^sull\'exchange non resta nessuna posizione su "SOL"$'))
def nothing_on_the_exchange(bench: SharedAccount) -> None:
    assert bench.activity.activities[bench.account_id].positions == ()


@then(parsers.re(r'^"(?P<first>\w+)" e "(?P<second>\w+)" mantengono ciascuno la propria quota aperta$'))
def both_keep_their_quota(bench: SharedAccount, first: str, second: str) -> None:
    seen = [(bench.position(name).side, bench.position(name).size) for name in (first, second)]
    assert seen == [(TradeSide.LONG, Decimal(10)), (TradeSide.SHORT, Decimal(10))]


@then(parsers.re(rf'^"(?P<name>\w+)" realizza {number("gain")} USDC di guadagno, meno le sue commissioni$'))
def realizes(bench: SharedAccount, name: str, gain: str) -> None:
    state = bench.state(name)
    own_fees = sum((entry.execution.fee for entry in bench.ledger.entries_of(bench.flow(name).id)), Decimal(0))
    assert state.realized_pnl == amount(gain)
    assert state.fees == own_fees > 0
    assert state.funds == CAPITAL + amount(gain) - own_fees


@then(parsers.re(rf'^la quota di "(?P<name>\w+)" resta aperta con ingresso a {number("price")}$'))
def quota_stays_open(bench: SharedAccount, name: str, price: str) -> None:
    assert (bench.position(name).side, bench.position(name).entry_price) == (TradeSide.SHORT, amount(price))


@given(parsers.re(rf"^un funding con cui chi è al rialzo paga {number('paid')} USDC ogni {number('every')} SOL$"))
def funding_rate(bench: SharedAccount, paid: str, every: str) -> None:
    bench.funding_per_unit = amount(paid) / amount(every)


@when(
    parsers.re(rf"^l'exchange addebita il funding sulla posizione di {number('size')} SOL$"),
    target_fixture="charged",
)
def charges_funding(bench: SharedAccount, size: str) -> Decimal:
    assert bench.net == amount(size)
    return bench.pay_funding()


@then(parsers.re(rf'^"(?P<name>\w+)" paga {number("paid")} USDC e "(?P<other>\w+)" incassa {number("received")} USDC$'))
def funding_divided(  # noqa: PLR0917 - the values the step names
    bench: SharedAccount, charged: Decimal, name: str, paid: str, other: str, received: str
) -> None:
    shares = (bench.state(name).funding, bench.state(other).funding)
    assert shares == (-amount(paid), amount(received))
    assert sum(shares) == charged


@pytest.fixture
def platform() -> Platform:
    platform = Platform()
    platform.model_catalog = scenario_catalog()
    return platform


@pytest.fixture
def positions(platform: Platform) -> SharedPositions:
    return SharedPositions(platform)


@given("un conto con un solo flusso", target_fixture="only_flow")
def one_flow(platform: Platform) -> Flow:
    created = add_flow(platform, Lifecycle(), "anna", "alfa", assets=("SOL",))
    platform.use_cases_of("anna").change_flow_status.execute(ChangeFlowStatusCommand(created.id, FlowAction.START))
    return created


@when("il flusso apre, protegge e chiude una posizione")
def opens_protects_and_closes(positions: SharedPositions, only_flow: Flow) -> None:
    positions.opens(only_flow, Decimal(30))
    positions.closes(only_flow)


@then("ordini, stop, risultati e storico sono quelli di oggi")
def as_for_a_flow_alone(platform: Platform, positions: SharedPositions, only_flow: Flow) -> None:
    opening, closing = platform.order_exchange.sent
    assert (opening.reduce_only, closing.reduce_only, closing.quota_entry_price) == (False, True, None)
    assert (positions.held(), closing.size) == (None, opening.size)
    ((_, stop_placed),) = platform.protections.placed
    assert (stop_placed.kind, stop_placed.flow_id) == (ProtectionKind.STOP_LOSS, only_flow.id.value)
    assert platform.protections.protections == []
    assert [each for orders in platform.protection_exchange.resting.values() for each in orders] == []
    assert platform.ledger.quotas_of(only_flow.assigned_account_id) == ()
    history = platform.orders_of(only_flow.tenant_id).orders
    assert [order.flow_execution == order.execution for order in history] == [True, True]


@pytest.fixture
def stops(platform: Platform, bench: SharedAccount) -> QuotaStops:
    """The flows of the background of the rule, on the platform, which sends their orders with their protections."""
    return QuotaStops(platform, tuple(flow.name.value for flow in bench.store.flows))


@given(parsers.re(rf'^"(?P<name>\w+)" con {number("size")} SOL al rialzo, stop a {number("stop")}$'))
def long_quota_with_stop(stops: QuotaStops, name: str, size: str, stop: str) -> None:
    stops.opens(name, Direction.LONG, amount(size), amount(stop))


@given(parsers.re(rf'^"(?P<name>\w+)" con {number("size")} SOL al ribasso, stop a {number("stop")}$'))
def short_quota_with_stop(stops: QuotaStops, name: str, size: str, stop: str) -> None:
    stops.opens(name, Direction.SHORT, amount(size), amount(stop))


@given(parsers.re(rf'^"(?P<name>\w+)" con {number("size")} SOL al rialzo senza stop, oltre alla quota di "alfa"$'))
def long_quota_without_stop(stops: QuotaStops, name: str, size: str) -> None:
    # In place of the quota of the background, which the flow closes first.
    stops.closes(name)
    stops.opens(name, Direction.LONG, amount(size), None)


@when(parsers.re(rf"^il prezzo (?:scende|sale) a {number('price')}$"), target_fixture="net_of")
def price_moves(stops: QuotaStops, price: str) -> Callable[[], Decimal]:
    stops.reaches(amount(price))
    return stops.exchange_size


@when("le quote sono aperte")
def quotas_open(stops: QuotaStops) -> None:
    stops.check()


@when(parsers.re(r'^"(?P<name>\w+)" chiude la sua quota$'))
def closes_its_quota(stops: QuotaStops, name: str) -> None:
    stops.closes(name)


@then(parsers.re(r'^la quota di "(?P<name>\w+)" è chiusa$'))
def quota_closed(stops: QuotaStops, name: str) -> None:
    assert stops.quota(name) is None
    assert [(told[0], told[3]) for told in stops.notices.told] == [(name, "stop loss")]


@then(parsers.re(r'^la quota di "(?P<name>\w+)" resta aperta$'))
def quota_open(stops: QuotaStops, name: str) -> None:
    assert stops.quota(name) == Decimal(-4)


@then(parsers.re(r"^sull'exchange c'è uno stop per l'intera posizione complessiva$"))
def stop_for_the_net_position(stops: QuotaStops) -> None:
    assert stops.stops_on_exchange() == {"alfa": stops.exchange_size()}
    assert stops.exchange_size() == Decimal(6)


@then("lo stop sull'exchange copre al più la quantità dei flussi che hanno lo stop")
def stop_only_for_who_has_one(stops: QuotaStops) -> None:
    assert stops.stops_on_exchange() == {"alfa": Decimal(10)}
    assert stops.exchange_size() == Decimal(15)


@then(parsers.re(rf"^lo stop sull'exchange copre i {number('size')} SOL rimasti$"))
def stop_covers_what_is_left(stops: QuotaStops, size: str) -> None:
    assert stops.stops_on_exchange() == {"alfa": amount(size)}


@dataclass
class TradedQuotas:
    """The flows of the rule on the platform and its worker: they open with their orders on an exchange that keeps one
    position for the account, and the worker records and reconciles what the exchange shows."""

    cycles: FlowCycles = field(default_factory=FlowCycles)
    sent_before: int = 0
    # The price each flow entered at.
    entries: dict[str, Decimal] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.platform = self.cycles.platform
        self.positions = SharedPositions(self.platform)
        self.platform.markets[HYPERLIQUID].prices["SOL"] = Decimal(100)

    def open(self, name: str, value: Decimal) -> None:
        flow = self.cycles.add_flow("anna", name, assets=("SOL",))
        self.positions.opens(flow, value)

    @property
    def account_id(self) -> UUID:
        return self.cycles.flow("alfa").assigned_account_id

    @property
    def address(self) -> str:
        return self.cycles.credentials_of("alfa").value("account_address")

    def record(self) -> None:
        tenant_id = self.cycles.flow("alfa").tenant_id
        self.cycles.record_executions_of(tenant_id).execute(RecordAccountExecutionsCommand(self.account_id))

    def quotas(self) -> dict[str, Decimal]:
        names = {flow.id: flow.name.value for flow in self.platform.flows.flows}
        return {names[quota.flow_id]: quota.size for quota in self.platform.ledger.quotas_of(self.account_id)}

    def ledger_of(self, name: str) -> list[LedgerEntry]:
        return self.platform.ledger.entries_of(self.cycles.flow(name).id)


@pytest.fixture
def traded() -> TradedQuotas:
    return TradedQuotas()


@given(parsers.re(r"^i flussi .* con quote aperte sullo stesso asset dello stesso conto$"))
def flows_with_open_quotas(traded: TradedQuotas) -> None:
    traded.open("alfa", Decimal(1000))
    traded.open("beta", Decimal(500))
    traded.record()
    assert traded.quotas() == {"alfa": Decimal(10), "beta": Decimal(5)}
    traded.entries = {name: traded.ledger_of(name)[-1].execution.price for name in ("alfa", "beta")}


@when("l'exchange liquida la posizione")
def exchange_liquidates(traded: TradedQuotas) -> None:
    reader = traded.platform.activity_reader
    held = Decimal(15)
    reader.executions[traded.address].append(
        Execution(
            "liquidation",
            "liquidation",
            None,
            "SOL",
            -held,
            Decimal(50),
            Decimal(3),
            Decimal(-750),
            held,
            liquidation=True,
            executed_at=STARTED_AT + timedelta(minutes=1),
        )
    )
    reader.activities[traded.address] = an_activity()
    traded.platform.order_exchange.positions.clear()
    traded.record()


@then("tutte le quote sull'asset sono chiuse al prezzo di liquidazione")
def every_quota_liquidated(traded: TradedQuotas) -> None:
    assert traded.quotas() == {}
    closings = [traded.ledger_of(name)[-1] for name in ("alfa", "beta")]
    assert [(entry.kind, entry.execution.price, entry.execution.size) for entry in closings] == [
        (ExecutionKind.LIQUIDATION, Decimal(50), Decimal(-10)),
        (ExecutionKind.LIQUIDATION, Decimal(50), Decimal(-5)),
    ]
    assert [entry.flow_pnl for entry in closings] == [
        (Decimal(50) - traded.entries["alfa"]) * 10,
        (Decimal(50) - traded.entries["beta"]) * 5,
    ]


@then("il costo della liquidazione va alle quote nella direzione della posizione, in proporzione alla quantità")
def cost_in_proportion(traded: TradedQuotas) -> None:
    assert [traded.ledger_of(name)[-1].execution.fee for name in ("alfa", "beta")] == [Decimal(2), Decimal(1)]


@when("la posizione letta dall'exchange non è la somma delle quote")
def position_does_not_match(traded: TradedQuotas) -> None:
    cycles = traded.cycles
    traded.platform.hyperliquid.accept(cycles.credentials_of("alfa"), amount=Decimal(1000))
    cycles.limits.set("SOL", market_price=Decimal(100))
    extra = a_position("SOL", size=Decimal(17), mark_price=Decimal(100))
    traded.platform.activity_reader.activities[traded.address] = an_activity(positions=(extra,))
    cycles.model.text = json.dumps({"decisioni": [{"asset": "SOL", **OPENING}]})
    traded.sent_before = len(traded.platform.order_exchange.sent)
    cycles.run("alfa", "10:15")


@then("la piattaforma apre un allarme sul conto e non fa nuove aperture sull'asset")
def alarm_and_no_opening(traded: TradedQuotas) -> None:
    tenant_id = traded.cycles.flow("alfa").tenant_id
    assert [
        (alert.cause.kind, alert.cause.resource.resource_id) for alert in traded.platform.alerts_of(tenant_id).alerts
    ] == [(AlertKind.UNATTRIBUTABLE_POSITION, traded.account_id)]
    assert len(traded.platform.order_exchange.sent) == traded.sent_before
    checked = traded.cycles.last_record("alfa").document(CycleStep.RISK_CHECK)
    assert "diversa dalla somma delle quote dei flussi" in json.dumps(checked, ensure_ascii=False)
