import json
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from autotrading.application.flows.list_closed_positions import ListClosedPositionsCommand
from autotrading.application.flows.ports import ReconciliationAlarmPorts
from autotrading.application.flows.reconcile_account import ReconcileAccountCommand, ReconcileAccountUseCase
from autotrading.application.flows.record_account_executions import RecordAccountExecutionsUseCase
from autotrading.application.flows.record_flow_closing import RecordFlowClosingUseCase
from autotrading.application.flows.record_outside_closing import RecordOutsideClosingUseCase
from autotrading.application.flows.record_protection_closing import RecordProtectionClosingUseCase
from autotrading.application.flows.remove_account_with_flows import RemoveAccountWithFlowsCommand
from autotrading.application.flows.stop_flow import StopFlowCommand
from autotrading.application.notifications.notify_flow_event import NotifyFlowEventUseCase
from autotrading.application.notifications.notify_position_closed import NotifyPositionClosedUseCase
from autotrading.application.orders.close_position import ClosePositionCommand
from autotrading.domain.flows.account_reconciliation import AccountReading, ProtectionClosing
from autotrading.domain.flows.closed_position import ClosedPosition, CloseReason, PositionEnd
from autotrading.domain.flows.execution_mode import ExecutionMode
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.execution import Execution
from autotrading.domain.orders.flow_link import FlowLink
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.order import Order, OrderOrigin, OrderRequest, OrderSource
from autotrading.domain.orders.slippage import Slippage
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.account_repository import InMemoryAccountRepositoryAdapter
from tests.fakes.alert_repository import InMemoryAlertRepositoryAdapter
from tests.fakes.closed_position_repository import InMemoryClosedPositionRepositoryAdapter
from tests.fakes.exit_plan_repository import InMemoryExitPlanRepositoryAdapter
from tests.fakes.flow_openings import InMemoryFlowOpeningsAdapter
from tests.fakes.flow_repository import InMemoryFlowRepositoryAdapter
from tests.fakes.protection_closings import InMemoryProtectionClosingsAdapter
from tests.fakes.reconciliation_alarm_notices import FakeReconciliationAlarmNoticeAdapter
from tests.fakes.reconciliation_repository import InMemoryReconciliationRepositoryAdapter
from tests.support.activity import READ_AT, a_fill, an_activity
from tests.support.flow_cycles import FlowCycles
from tests.support.flow_cycles import at as cycle_at
from tests.support.flows import ACCOUNT, a_flow, account_id_of
from tests.support.lifecycle_steps import hold_position
from tests.support.orders import a_flow_order
from tests.support.platform import Platform
from tests.support.steps import quoted

scenarios(
    "E1-flussi-autonomi/F1.7-registrazione-e-consultazione/R1.7.2-storico-delle-posizioni-chiuse/api/R1.7.2-storico-delle-posizioni-chiuse.feature"
)

DAY = datetime(2026, 11, 12, tzinfo=UTC)
# The flow order opens about 20 USDC of BTC at leverage 2: a liquidation loses about its margin of 10 USDC.
LIQUIDATION_LOSS = Decimal(-9)


def amount(text: str) -> Decimal:
    """An amount as the scenarios write it: dots between the thousands, a comma before the decimals."""
    return Decimal(text.replace(".", "").replace(",", "."))


def at(text: str) -> datetime:
    hours, minutes = (int(part) for part in text.split(":"))
    return DAY.replace(hour=hours, minute=minutes)


@dataclass(frozen=True)
class Opening:
    asset: str = "BTC"
    side: TradeSide = TradeSide.LONG
    leverage: int = 2
    margin: Decimal = Decimal(50)
    price: Decimal = Decimal(100)
    at: datetime = DAY


type HistoryPorts = tuple[
    InMemoryFlowRepositoryAdapter,
    InMemoryFlowOpeningsAdapter,
    InMemoryClosedPositionRepositoryAdapter,
    NotifyPositionClosedUseCase,
    InMemoryExitPlanRepositoryAdapter,
]


@dataclass
class History:
    platform: Platform = field(default_factory=Platform)
    flows: dict[str, Flow] = field(default_factory=dict)
    owners: dict[str, str] = field(default_factory=dict)
    opening: Opening = field(default_factory=Opening)
    consulted: list[ClosedPosition] = field(default_factory=list)

    def close(self, flow: str, reason: CloseReason, closing: PositionEnd, fees: Decimal = Decimal(0)) -> None:
        owner, opening = self.flows[flow], self.opening
        self.platform.closed_positions.positions.append(
            ClosedPosition(
                tenant_id=owner.tenant_id,
                flow_id=owner.id,
                asset=opening.asset,
                side=opening.side,
                leverage=opening.leverage,
                margin=opening.margin,
                opening=PositionEnd(opening.price, opening.at),
                closing=closing,
                fees=fees,
                reason=reason,
            )
        )

    def operating_with_open_position(self, flow: str) -> UUID:
        """The flow active on an account of its owner, holding the position its own executed order opened."""
        owner = self.owners[flow]
        account_id = account_id_of(self.platform, owner)
        operating = replace(self.flows[flow], account_id=account_id, status=FlowStatus.ACTIVE)
        self.platform.flows.flows[self.platform.flows.flows.index(self.flows[flow])] = operating
        self.flows[flow] = operating
        self.platform.orders_of(operating.tenant_id).add(a_flow_order(account_id, operating.id.value))
        hold_position(self.platform, owner, ACCOUNT, "BTC")
        return account_id

    def stop(self, flow: str) -> None:
        owner = self.owners[flow]
        self.operating_with_open_position(flow)
        command = StopFlowCommand(self.flows[flow].id, self.platform.user_id_of(owner))
        self.platform.use_cases_of(owner).stop_flow.execute(command)

    def remove_account(self, flow: str) -> None:
        owner = self.owners[flow]
        account_id = self.operating_with_open_position(flow)
        command = RemoveAccountWithFlowsCommand(account_id, self.platform.user_id_of(owner), confirmed=True)
        self.platform.use_cases_of(owner).remove_account_with_flows.execute(command)

    def close_by_hand(self, flow: str) -> None:
        owner = self.owners[flow]
        account_id = self.operating_with_open_position(flow)
        command = ClosePositionCommand(account_id, "BTC", self.platform.user_id_of(owner))
        self.platform.use_cases_of(owner).close_position.execute(command)

    def liquidate(self, flow: str) -> None:
        """The exchange liquidates the position: the reconciliation of the next cycle finds it gone (R1.6.2)."""
        account_id = self.operating_with_open_position(flow)
        operating = self.flows[flow]
        self.platform.account_activity.activities[account_id] = an_activity()
        self.platform.account_activity.executions[account_id] = [
            a_fill("BTC", None, realized_pnl=LIQUIDATION_LOSS, liquidation=True)
        ]
        readings = InMemoryReconciliationRepositoryAdapter()
        readings.save_reading(
            AccountReading(account_id, READ_AT - timedelta(minutes=5), {operating.id: frozenset({"BTC"})})
        )
        flows = InMemoryFlowRepositoryAdapter(self.platform.flows, operating.tenant_id)
        history = RecordOutsideClosingUseCase(
            *self.history_ports(operating.tenant_id), self.platform.cancel_protections(operating.tenant_id)
        )
        record = RecordAccountExecutionsUseCase(
            flows,
            self.platform.account_activity,
            self.platform.platform_orders,
            self.platform.ledger,
            self.platform.account_activity,
        )
        accounts = InMemoryAccountRepositoryAdapter(self.platform.accounts, operating.tenant_id)
        alarms = ReconciliationAlarmPorts(accounts, accounts, FakeReconciliationAlarmNoticeAdapter())
        reconciliation = ReconcileAccountUseCase(
            flows,
            self.platform.account_activity,
            readings,
            history,
            record,
            self.platform.ledger,
            InMemoryProtectionClosingsAdapter(),
            alarms,
            InMemoryAlertRepositoryAdapter(self.platform.alerts, operating.tenant_id),
        )
        reconciliation.execute(ReconcileAccountCommand(operating.id))

    def history_ports(self, tenant_id: TenantId) -> HistoryPorts:
        """What every recording of a closing reads and writes, as the worker composes it."""
        notify = self.platform.worker_for(tenant_id).notify
        return (
            InMemoryFlowRepositoryAdapter(self.platform.flows, tenant_id),
            InMemoryFlowOpeningsAdapter(self.platform.orders_of(tenant_id)),
            InMemoryClosedPositionRepositoryAdapter(self.platform.closed_positions, tenant_id),
            NotifyPositionClosedUseCase(NotifyFlowEventUseCase(notify, self.platform.flow_status), "USDC"),
            InMemoryExitPlanRepositoryAdapter(self.platform.exit_plans, tenant_id),
        )

    def position(self) -> ClosedPosition:
        assert len(self.consulted) == 1, self.consulted
        return self.consulted[0]


@pytest.fixture
def history() -> History:
    return History()


@given(quoted('che "{user}" ha il flusso "{flow}"'))
def flow_of_user(history: History, user: str, flow: str) -> None:
    created = a_flow(history.platform.tenant_of(user), name=flow)
    history.platform.flows.flows.append(created)
    history.flows[flow] = created
    history.owners[flow] = user


@given(
    parsers.re(
        r'^che il flusso "(?P<flow>[^"]+)" ha aperto alle (?P<opened>\d\d:\d\d) una posizione (?P<side>long|short) su '
        r'"(?P<asset>[^"]+)" con leva (?P<leverage>\d+) e margine (?P<margin>[\d,]+) USDC al prezzo (?P<price>[\d,]+)$'
    )
)
def opened_position(
    history: History, *, flow: str, opened: str, side: str, asset: str, leverage: str, margin: str, price: str
) -> None:
    assert flow in history.flows
    history.opening = Opening(asset, TradeSide(side), int(leverage), amount(margin), amount(price), at(opened))


@given(
    parsers.re(
        r"^che l'agente l'ha chiusa alle (?P<closed>\d\d:\d\d) al prezzo (?P<price>[\d,]+) con commissioni totali "
        r"(?P<fees>[\d,]+) USDC$"
    )
)
def agent_closed(history: History, closed: str, price: str, fees: str) -> None:
    (flow,) = history.flows
    history.close(flow, CloseReason.AGENT, PositionEnd(amount(price), at(closed)), amount(fees))


@given(parsers.re(r'^che una posizione del flusso "(?P<flow>[^"]+)" è stata chiusa per (?P<event>.+)$'))
def closed_for_event(history: History, flow: str, event: str) -> None:
    # The stop and the removal of the account close the position through the platform itself (R1.1.5, R1.1.8).
    if event == "stop del flusso":
        history.stop(flow)
        return
    if event == "rimozione del conto":
        history.remove_account(flow)
        return
    if event == "chiusura manuale dell'utente":
        history.close_by_hand(flow)
        return
    assert event == "liquidazione sull'exchange", event
    history.liquidate(flow)


@given(parsers.re(r'^che il flusso "(?P<flow>[^"]+)" ha chiuso posizioni alle (?P<instants>.+)$'))
def closed_at_instants(history: History, flow: str, instants: str) -> None:
    for instant in instants.replace(" e alle ", ", alle ").split(", alle "):
        history.close(flow, CloseReason.AGENT, PositionEnd(Decimal(100), at(instant.strip())))


@when(quoted('"{user}" consulta lo storico delle posizioni chiuse del flusso "{flow}"'))
def consult_history(history: History, user: str, flow: str) -> None:
    command = ListClosedPositionsCommand(history.flows[flow].id.value)
    history.consulted = list(history.platform.use_cases_of(user).list_closed_positions.execute(command).positions)


@then(
    parsers.re(
        r'^lo storico contiene la posizione (?P<side>long|short) su "(?P<asset>[^"]+)" con leva (?P<leverage>\d+), '
        r"apertura (?P<opening>[\d,]+) e chiusura (?P<closing>[\d,]+)$"
    )
)
def history_contains(history: History, *, side: str, asset: str, leverage: str, opening: str, closing: str) -> None:
    position = history.position()
    assert (position.side.value, position.asset, position.leverage) == (side, asset, int(leverage))
    assert (position.opening.price, position.closing.price) == (amount(opening), amount(closing))


@then(parsers.re(r"^la posizione ha durata (?P<hours>\d+) ore e (?P<minutes>\d+) minuti$"))
def position_duration(history: History, hours: str, minutes: str) -> None:
    assert history.position().duration == timedelta(hours=int(hours), minutes=int(minutes))


@then(
    parsers.re(
        r"^la posizione ha PnL (?P<pnl>[\d,]+) USDC pari al (?P<percent>[\d,]+)% del margine e commissioni "
        r"(?P<fees>[\d,]+) USDC$"
    )
)
def position_result(history: History, pnl: str, percent: str, fees: str) -> None:
    position = history.position()
    assert position.pnl == amount(pnl)
    assert position.pnl_percent_of_margin == amount(percent)
    assert position.fees == amount(fees)


@then(quoted('la posizione ha motivo di chiusura "{reason}"'))
def position_reason(history: History, reason: str) -> None:
    assert history.position().reason.value == reason


@then(parsers.re(r"^lo storico elenca le posizioni chiuse alle (?P<instants>.+)$"))
def history_order(history: History, instants: str) -> None:
    expected = [at(instant.strip()) for instant in instants.replace(" e ", ", ").split(", ")]
    assert [position.closing.at for position in history.consulted] == expected


def a_decision(asset: str, action: str) -> dict[str, object]:
    return {
        "asset": asset,
        "azione": action,
        "direzione": "long",
        "quota": 0.05,
        "leva": 3,
        "obiettivo": None,
        "stop": None,
        "invalidazione": None,
        "confidenza": 70,
        "ragionamento": "r",
    }


@given(
    parsers.re(
        r'^che il flusso "(?P<flow>[^"]+)" ha aperto una posizione su "(?P<asset>[^"]+)" nel ciclo delle '
        r"(?P<opened>\d\d:\d\d) e l'agente l'ha chiusa nel ciclo delle (?P<closed>\d\d:\d\d)$"
    )
)
def opened_and_closed_by_cycles(history: History, flow: str, asset: str, opened: str, closed: str) -> None:
    """The cycles the worker runs open and close the position: the history keeps both cycles (R1.7.2)."""
    flow_cycles = FlowCycles()
    flow_cycles.add_flow(history.owners[flow], flow, assets=(asset,))
    flow_cycles.model.text = json.dumps({"decisioni": [a_decision(asset, "apri")]})
    flow_cycles.run(flow, opened)
    flow_cycles.model.text = json.dumps({"decisioni": [a_decision(asset, "chiudi")]})
    flow_cycles.run(flow, closed)
    history.platform = flow_cycles.platform
    history.flows[flow] = flow_cycles.flow(flow)


@then(
    parsers.re(
        r"^la posizione ha ciclo di apertura delle (?P<opened>\d\d:\d\d) "
        r"e ciclo di chiusura delle (?P<closed>\d\d:\d\d)$"
    )
)
def position_cycles(history: History, opened: str, closed: str) -> None:
    position = history.position()
    assert (position.opening.cycle, position.closing.cycle) == (cycle_at(opened), cycle_at(closed))


@then("la posizione ha per istanti di apertura e di chiusura quelli delle due esecuzioni")
def position_instants(history: History) -> None:
    position = history.position()
    orders = history.platform.orders_of(position.tenant_id).orders
    executed = [order.execution.executed_at for order in orders if order.execution]
    assert len(executed) == 2
    assert [position.opening.at, position.closing.at] == executed


# The opening of a position split in the part at limit and, once the wait expired, the rest at market (Bug 818, ADR
# apertura-del-flusso-come-somma-degli-ordini-dello-stesso-ciclo). The fee of the closing is kept apart, so the fees of
# the opening read as the fees of the position less it.
LIMIT_WAIT_MINUTES = 5
CLOSING_FEE = Decimal("0.07")
CLOSING_PRICE = Decimal(1)


@dataclass(frozen=True, slots=True)
class PlannedOpening:
    """The opening a cycle of the flow decided: its parts are the orders the exchange executed for it."""

    cycle: datetime
    side: TradeSide
    asset: str
    leverage: int
    size: Decimal


def limit_flow(history: History) -> Flow:
    """The flow of the background, executing its orders at limit with a wait."""
    (name,) = history.flows
    flow = history.flows[name]
    configuration = replace(flow.configuration, execution=ExecutionMode.LIMIT, limit_wait_minutes=LIMIT_WAIT_MINUTES)
    at_limit = replace(flow, configuration=configuration)
    history.platform.flows.flows[history.platform.flows.flows.index(flow)] = at_limit
    history.flows[name] = at_limit
    return at_limit


def the_flow(history: History) -> Flow:
    (flow,) = history.flows.values()
    return flow


def record_part(
    history: History,
    planned: PlannedOpening,
    *,
    requested: Decimal,
    execution: Execution,
    limit: bool,
    reduce_only: bool = False,
) -> None:
    """An order the cycle of the opening sent, recorded with what the exchange executed of it."""
    flow = the_flow(history)
    market_order = replace(
        MarketOrder.opening(planned.asset, Direction(planned.side.value), requested, Slippage.default()),
        reduce_only=reduce_only,
    )
    source = OrderSource(OrderOrigin.FLOW, flow=FlowLink(flow.id.value, planned.cycle, planned.asset))
    limit_price = execution.average_price if limit else None
    request = OrderRequest(flow.assigned_account_id, source, planned.leverage, market_order, limit_price=limit_price)
    history.platform.orders_of(flow.tenant_id).add(Order.executed(request, execution))


@dataclass
class SplitOpenings:
    """The opening the scenario follows and the instant of its last part."""

    planned: PlannedOpening | None = None
    last_at: datetime = DAY

    def opening(self) -> PlannedOpening:
        assert self.planned is not None
        return self.planned


@pytest.fixture
def split() -> SplitOpenings:
    return SplitOpenings()


@given(
    parsers.re(
        r"^un flusso con esecuzione a limite che nel ciclo delle (?P<cycle>\d\d:\d\d) apre (?P<side>long|short) "
        r"(?P<size>[\d.,]+) (?P<asset>[A-Z]+) con leva (?P<leverage>\d+)$"
    )
)
def limit_flow_opening(
    history: History, split: SplitOpenings, *, cycle: str, side: str, size: str, asset: str, leverage: str
) -> None:
    limit_flow(history)
    split.planned = PlannedOpening(at(cycle), TradeSide(side), asset, int(leverage), amount(size))


@given(
    parsers.re(
        r"^la parte a limite eseguita per (?P<size>[\d.,]+) [A-Z]+ a (?P<price>[\d.,]+) "
        r"con commissioni (?P<fee>[\d.,]+)$"
    )
)
def limit_part(history: History, split: SplitOpenings, size: str, price: str, fee: str) -> None:
    planned = split.opening()
    split.last_at = planned.cycle + timedelta(minutes=1)
    execution = Execution(amount(size), amount(price), amount(fee), Decimal(0), split.last_at)
    record_part(history, planned, requested=planned.size, execution=execution, limit=True)


@given(
    parsers.re(
        r"^scaduta l'attesa, il resto a mercato eseguito per (?P<size>[\d.,]+) [A-Z]+ a (?P<price>[\d.,]+) "
        r"con commissioni (?P<fee>[\d.,]+)$"
    )
)
def market_rest(history: History, split: SplitOpenings, size: str, price: str, fee: str) -> None:
    planned = split.opening()
    split.last_at = planned.cycle + timedelta(minutes=LIMIT_WAIT_MINUTES)
    execution = Execution(amount(size), amount(price), amount(fee), Decimal(0), split.last_at)
    record_part(history, planned, requested=amount(size), execution=execution, limit=False)


@given(
    parsers.re(
        r"^un flusso con esecuzione a limite che apre (?P<side>long|short) (?P<size>[\d.,]+) (?P<asset>[A-Z]+) "
        r"a (?P<price>[\d.,]+) con leva (?P<leverage>\d+)$"
    )
)
def whole_limit_opening(
    history: History, split: SplitOpenings, *, side: str, size: str, asset: str, price: str, leverage: str
) -> None:
    limit_flow(history)
    split.planned = PlannedOpening(at("10:00"), TradeSide(side), asset, int(leverage), amount(size))
    split.last_at = split.planned.cycle + timedelta(minutes=1)
    execution = Execution(amount(size), amount(price), Decimal(0), Decimal(0), split.last_at)
    record_part(history, split.planned, requested=amount(size), execution=execution, limit=True)


@given(
    parsers.re(
        r"^un flusso che ha aperto e chiuso (?P<side>long|short) (?P<asset>[A-Z]+) nel ciclo delle "
        r"(?P<cycle>\d\d:\d\d)$"
    )
)
def opened_and_closed_in_cycle(history: History, side: str, asset: str, cycle: str) -> None:
    earlier = PlannedOpening(at(cycle), TradeSide(side), asset, 1, Decimal("0.1"))
    opened_at, closed_at = earlier.cycle + timedelta(seconds=1), earlier.cycle + timedelta(seconds=2)
    opening = Execution(earlier.size, Decimal(40000), Decimal(1), Decimal(0), opened_at)
    record_part(history, earlier, requested=earlier.size, execution=opening, limit=False)
    closing = Execution(earlier.size, Decimal(41000), Decimal(1), Decimal(100), closed_at)
    record_part(history, earlier, requested=earlier.size, execution=closing, limit=False, reduce_only=True)


@given(
    parsers.re(
        r"^che nel ciclo delle (?P<cycle>\d\d:\d\d) apre di nuovo (?P<side>long|short) (?P<size>[\d.,]+) "
        r"(?P<asset>[A-Z]+) a (?P<price>[\d.,]+) con leva (?P<leverage>\d+)$"
    )
)
def opened_again(
    history: History, split: SplitOpenings, *, cycle: str, side: str, size: str, asset: str, price: str, leverage: str
) -> None:
    split.planned = PlannedOpening(at(cycle), TradeSide(side), asset, int(leverage), amount(size))
    split.last_at = split.planned.cycle + timedelta(seconds=1)
    execution = Execution(amount(size), amount(price), Decimal(0), Decimal(0), split.last_at)
    record_part(history, split.planned, requested=amount(size), execution=execution, limit=False)


@when(parsers.re(r"^la posizione si chiude per (?P<reason>stop loss|take profit|decisione dell'agente)$"))
def position_closes(history: History, split: SplitOpenings, reason: str) -> None:
    flow, planned = the_flow(history), split.opening()
    closed_at = split.last_at + timedelta(hours=1)
    ports = history.history_ports(flow.tenant_id)
    if CloseReason(reason) is CloseReason.AGENT:
        closing = Execution(planned.size, CLOSING_PRICE, CLOSING_FEE, Decimal(0), closed_at)
        RecordFlowClosingUseCase(*ports).execute(flow.id.value, closed_at, planned.asset, closing)
        return
    protection = ProtectionClosing(flow.id, planned.asset, CloseReason(reason), Decimal(0), CLOSING_FEE, closed_at)
    RecordProtectionClosingUseCase(*ports, history.platform.cancel_protections(flow.tenant_id)).execute(protection)


def closed_position(history: History) -> ClosedPosition:
    """The position the history of the flow shows, as its user consults it."""
    (owner,) = history.owners.values()
    command = ListClosedPositionsCommand(the_flow(history).id.value)
    history.consulted = list(history.platform.use_cases_of(owner).list_closed_positions.execute(command).positions)
    return history.position()


@then(parsers.re(r"^la posizione chiusa riporta prezzo di apertura (?P<price>[\d.,]+) e margine (?P<margin>[\d.,]+)$"))
def closed_position_opening(history: History, price: str, margin: str) -> None:
    position = closed_position(history)
    assert position.opening.price == amount(price)
    assert position.margin == amount(margin)


@then(parsers.re(r"^le commissioni di apertura sono (?P<fees>[\d.,]+)$"))
def opening_fees(history: History, fees: str) -> None:
    assert closed_position(history).fees - CLOSING_FEE == amount(fees)
