"""The partial close the agent decides, on the cycles the worker runs (R5.4.1).

ADR-chiusura-parziale-in-percentuale: with the option of the flow on, the close carries the percentage of the
position, checked by the risk check on the size and the price of the position and on the exchange minimum, and the
reduce-only order takes that part of it. With the option off, a partial close of the agent is not conforming. The
account of the exchange follows every order the scenario sends, so the reconciliations of the cycle read what the orders
did and the position the flow expects stays the one on the account.

ADR-chiusura-parziale-a-limite-seguita-per-la-sola-parte: with the execution at limit the closing of a part waits on
the book and the periodic check of the accounts follows it; at its expiry only what is missing of the part goes to the
market, the whole position only when what it leaves would be worth less than the exchange minimum.
"""

import json
from dataclasses import dataclass, replace
from datetime import timedelta
from decimal import Decimal

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from autotrading.application.flows.reconcile_open_accounts import ReconcileOpenAccountsCommand
from autotrading.domain.flows.closed_position import CloseReason
from autotrading.domain.flows.cycle_step import CycleStep
from autotrading.domain.flows.execution_mode import ExecutionMode
from autotrading.domain.flows.risk_limits import RiskLimits
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.market_depth import DepthLevel, MarketDepth
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.protection_kind import ProtectionKind
from autotrading.domain.orders.trading_access import TradingAccess
from autotrading.domain.orders.waiting_order import WaitingOrder
from tests.fakes.order_exchange import FEE_RATE, FakeOrderExchangeAdapter
from tests.support.flow_cycles import FlowCycles
from tests.support.mirrored_account import MirroredAccount
from tests.support.platform import HYPERLIQUID
from tests.support.steps import quoted

scenarios("E5-evoluzioni/F5.4-evoluzioni-operative/R5.4.1-chiusura-parziale/worker/R5.4.1-chiusura-parziale.feature")

USER = "anna"
FUNDS = Decimal(1000)
OPENING_LEVERAGE = 10
RESIDUAL_MINIMUM = Decimal(500)
OPTION_STATES = {"attiva": True, "spenta": False}
# The asset the closings at limit wait on, its price and its book one step a side, and the wait of the flow.
LIMIT_ASSET = "ETH"
LIMIT_ASSET_PRICE = Decimal(100)
LIMIT_BOOK = MarketDepth(bids=(DepthLevel(Decimal(99), Decimal(100)),), asks=(DepthLevel(Decimal(101), Decimal(100)),))
LIMIT_WAIT_MINUTES = 10
QUOTA_MARGIN = 1e-9


def number(text: str) -> Decimal:
    return Decimal(text.replace(",", "."))


def decision(asset: str, action: str, **fields: object) -> dict[str, object]:
    return {
        "asset": asset,
        "azione": action,
        "direzione": None,
        "quota": None,
        "leva": None,
        "obiettivo": None,
        "stop": None,
        "invalidazione": None,
        "togli_obiettivo": False,
        "confidenza": 70,
        "ragionamento": "si incassa una parte del guadagno",
        **fields,
    }


class PartialCloses:
    """The flow of the scenario, its account kept by its orders, and the cycles that run it."""

    def __init__(self, flow_cycles: FlowCycles) -> None:
        self.flow_cycles = flow_cycles
        self.flow = ""
        self.asset = ""
        self.sent_before = 0
        self.account = MirroredAccount(flow_cycles, Decimal(0))
        # Every execution at the market price, with the fee of the exchange and the PnL of the price moved since the
        # opening.
        flow_cycles.platform.order_exchange.price_impact = Decimal(1)
        flow_cycles.platform.order_exchange.realized_on_close = None

    @property
    def exchange(self) -> FakeOrderExchangeAdapter:
        return self.flow_cycles.platform.order_exchange

    def price_at(self, asset: str, price: Decimal) -> None:
        """The market of the asset at the price, as the exchange, its limits and the account show it."""
        exchange = self.exchange
        exchange.markets[asset] = replace(exchange.markets[asset], mid_price=price)
        self.flow_cycles.limits.set(asset, market_price=price)
        self.account.mark_at(price)

    def minimum_at(self, asset: str, minimum: Decimal) -> None:
        exchange = self.exchange
        exchange.markets[asset] = replace(exchange.markets[asset], min_order_value=minimum)
        self.flow_cycles.limits.set(asset, min_order_value=minimum)

    def answer(self, *decisions: dict[str, object]) -> None:
        self.flow_cycles.model.text = json.dumps({"decisioni": list(decisions)})

    def run(self, clock: str) -> None:
        self.sent_before = len(self.exchange.sent)
        self.flow_cycles.run(self.flow, clock)

    def held(self) -> HeldPosition | None:
        return self.account.held(self.asset)

    def funds(self) -> Decimal:
        """The funds of the flow the quotas are measured on: the capital less the fees of what it opened so far."""
        flow_id = self.flow_cycles.flow(self.flow).id
        totals = self.flow_cycles.platform.ledger.totals_of([flow_id])[flow_id]
        return FUNDS + totals.realized_pnl + totals.funding - totals.fees

    def waiting(self) -> list[WaitingOrder]:
        return [order for _, order in self.flow_cycles.platform.waiting_orders.orders]

    def access(self) -> TradingAccess:
        return TradingAccess(HYPERLIQUID, self.flow_cycles.credentials_of(self.flow).values)

    def take(self, closing: WaitingOrder, size: Decimal) -> None:
        """Someone takes the closing on the book up to the size: the account shows what was taken now."""
        before = self.exchange.executions.get(closing.id)
        access = self.access()
        self.exchange.fill_limit(closing.order, size, access)
        taken = size if before is None else size - before.filled_size
        self.account.followed(access, closing.order, replace(self.exchange.executions[closing.id], filled_size=taken))

    def check_accounts(self) -> None:
        """The periodic check of the accounts of the worker: the waiting orders first, then the reconciliation."""
        tenant_id = self.flow_cycles.flow(self.flow).tenant_id
        self.flow_cycles.open_accounts_of(tenant_id).execute(ReconcileOpenAccountsCommand())

    def closing_sent(self) -> MarketOrder:
        [closing] = [order for order in self.exchange.sent[self.sent_before :] if order.reduce_only]
        return closing

    def document(self, step: CycleStep) -> dict[str, object]:
        document = self.flow_cycles.last_record(self.flow).document(step)
        assert document is not None
        return dict(document)

    def risk_outcome(self) -> dict[str, object]:
        outcomes = self.document(CycleStep.RISK_CHECK)["esiti"]
        assert isinstance(outcomes, list)
        [outcome] = [outcome for outcome in outcomes if outcome["asset"] == self.asset]
        assert isinstance(outcome, dict)
        return outcome


@dataclass
class LimitClosing:
    """The closing at limit of the scenario, still on the book or concluded."""

    order: WaitingOrder | None = None

    def the_order(self) -> WaitingOrder:
        assert self.order is not None
        return self.order


@pytest.fixture
def limit_closing() -> LimitClosing:
    return LimitClosing()


@pytest.fixture
def flow_cycles() -> FlowCycles:
    return FlowCycles()


@pytest.fixture
def partial_closes(flow_cycles: FlowCycles) -> PartialCloses:
    return PartialCloses(flow_cycles)


# Given


@given(quoted('che il flusso "{flow}" ha una posizione long di {size} "{asset}" aperta a {price}'))
def long_position(partial_closes: PartialCloses, flow: str, size: str, asset: str, price: str) -> None:
    # The flow opened it in the cycle before, with its own order: the ledger knows the position it expects.
    cycles = partial_closes.flow_cycles
    partial_closes.flow, partial_closes.asset = flow, asset
    cycles.add_flow(USER, flow, assets=(asset,))
    cycles.reconfigure(
        flow,
        lambda configuration: replace(
            configuration, allocated_capital=FUNDS, risk_limits=RiskLimits(OPENING_LEVERAGE, Decimal(100))
        ),
    )
    partial_closes.account.follow(flow)
    partial_closes.price_at(asset, number(price))
    quota = number(size) * number(price) / OPENING_LEVERAGE / FUNDS
    partial_closes.answer(decision(asset, "apri", direzione="long", quota=float(quota), leva=OPENING_LEVERAGE))
    partial_closes.run("10:00")
    held = partial_closes.held()
    assert held is not None
    assert (held.direction, held.size, held.entry_price) == (Direction.LONG, number(size), number(price))


@given(parsers.re(r'^che "(?P<flow>[^"]+)" ha la chiusura parziale (?P<state>attiva|spenta)$'))
def partial_close_option(partial_closes: PartialCloses, flow: str, state: str) -> None:
    partial_closes.flow_cycles.reconfigure(
        flow, lambda configuration: replace(configuration, partial_close=OPTION_STATES[state])
    )


@given(quoted("che il residuo dopo la chiusura del {percent}% sarebbe sotto l'importo minimo dell'exchange"))
def residual_below_minimum(partial_closes: PartialCloses, percent: str) -> None:
    held = partial_closes.held()
    assert held is not None
    residual = held.size * (1 - number(percent) / 100) * held.entry_price
    closed = held.size * number(percent) / 100 * held.entry_price
    assert residual < RESIDUAL_MINIMUM <= closed
    partial_closes.minimum_at(partial_closes.asset, RESIDUAL_MINIMUM)


@given(
    quoted(
        'che il flusso "{flow}" esegue a limite con la chiusura parziale attiva e ha un long di {size} ' + LIMIT_ASSET
    )
)
def flow_at_limit_holding(partial_closes: PartialCloses, flow: str, size: str) -> None:
    # Opened at the market price in a cycle before the flow went at limit, so the ledger expects it.
    assert flow == partial_closes.flow
    cycles = partial_closes.flow_cycles
    assert cycles.flow(flow).configuration.partial_close
    cycles.reconfigure(flow, lambda configuration: replace(configuration, assets=(*configuration.assets, LIMIT_ASSET)))
    partial_closes.asset = LIMIT_ASSET
    partial_closes.price_at(LIMIT_ASSET, LIMIT_ASSET_PRICE)
    quota = number(size) * LIMIT_ASSET_PRICE / OPENING_LEVERAGE / partial_closes.funds()
    # A float a hair above the quota: one below would round the size down a step.
    above = float(quota) + QUOTA_MARGIN
    partial_closes.answer(decision(LIMIT_ASSET, "apri", direzione="long", quota=above, leva=OPENING_LEVERAGE))
    partial_closes.run("10:15")
    held = partial_closes.held()
    assert held is not None
    assert (held.direction, held.size) == (Direction.LONG, number(size))
    partial_closes.exchange.depths[LIMIT_ASSET] = LIMIT_BOOK
    cycles.reconfigure(
        flow,
        lambda configuration: replace(
            configuration, execution=ExecutionMode.LIMIT, limit_wait_minutes=LIMIT_WAIT_MINUTES
        ),
    )


@given(
    parsers.re(
        r"^che sul book c'è la chiusura a limite del (?P<percent>\d+)%, (?P<size>[\d,]+) ETH"
        r"(?:, di cui l'exchange ha eseguito (?P<filled>[\d,]+) ETH)?$"
    )
)
def closing_on_book(
    partial_closes: PartialCloses, limit_closing: LimitClosing, percent: str, size: str, filled: str | None
) -> None:
    partial_closes.answer(decision(LIMIT_ASSET, "chiudi", percentuale=int(percent)))
    partial_closes.run("10:30")
    (closing,) = partial_closes.waiting()
    assert (closing.order.coin, closing.order.size, closing.order.reduce_only) == (LIMIT_ASSET, number(size), True)
    limit_closing.order = closing
    if filled is not None:
        partial_closes.take(closing, number(filled))


@given(quoted("che {size} ETH varrebbero ora meno dell'importo minimo dell'exchange"))
def rest_below_minimum(partial_closes: PartialCloses, size: str) -> None:
    held = partial_closes.held()
    assert held is not None
    minimum = number(size) * LIMIT_ASSET_PRICE + 1
    assert held.size * LIMIT_ASSET_PRICE >= minimum
    partial_closes.minimum_at(LIMIT_ASSET, minimum)


# When


@when(quoted('l\'agente decide di chiudere il {percent}% della posizione su "{asset}" con il prezzo a {price}'))
def agent_closes_part_at_price(partial_closes: PartialCloses, percent: str, asset: str, price: str) -> None:
    partial_closes.price_at(asset, number(price))
    partial_closes.answer(decision(asset, "chiudi", percentuale=int(percent)))
    partial_closes.run("10:15")


@when(quoted('l\'agente decide di chiudere il {percent}% della posizione su "{asset}"'))
def agent_closes_part_of_asset(partial_closes: PartialCloses, percent: str, asset: str) -> None:
    partial_closes.answer(decision(asset, "chiudi", percentuale=int(percent)))
    partial_closes.run("10:15")


@when(quoted("l'agente decide di chiudere il {percent}% della posizione"))
def agent_closes_too_much(partial_closes: PartialCloses, percent: str) -> None:
    partial_closes.answer(decision(partial_closes.asset, "chiudi", percentuale=int(percent)))
    partial_closes.run("10:15")


@when(quoted("l'agente decide di chiudere il {percent}%"))
def agent_closes_part(partial_closes: PartialCloses, percent: str) -> None:
    partial_closes.answer(decision(partial_closes.asset, "chiudi", percentuale=int(percent)))
    partial_closes.run("10:15")


@when("l'ordine scade")
def order_expires(partial_closes: PartialCloses, limit_closing: LimitClosing) -> None:
    partial_closes.sent_before = len(partial_closes.exchange.sent)
    partial_closes.flow_cycles.clock.current = limit_closing.the_order().expires_at + timedelta(minutes=1)
    partial_closes.check_accounts()


@when("l'exchange esegue tutta la chiusura")
def exchange_executes_closing(partial_closes: PartialCloses, limit_closing: LimitClosing) -> None:
    closing = limit_closing.the_order()
    partial_closes.sent_before = len(partial_closes.exchange.sent)
    partial_closes.take(closing, closing.order.size)
    partial_closes.check_accounts()


# Then


@then(quoted('sono chiusi {size} "{asset}" con PnL realizzato lordo di {pnl} USDC, meno le commissioni'))
def part_closed(partial_closes: PartialCloses, size: str, asset: str, pnl: str) -> None:
    closing = partial_closes.closing_sent()
    assert (closing.coin, closing.direction, closing.size) == (asset, Direction.LONG, number(size))
    execution = partial_closes.exchange.executions[closing.id]
    assert execution.realized_pnl == number(pnl)
    assert execution.fee == number(size) * execution.average_price * FEE_RATE
    flow_id = partial_closes.flow_cycles.flow(partial_closes.flow).id
    totals = partial_closes.flow_cycles.platform.ledger.totals_of([flow_id])[flow_id]
    assert totals.realized_pnl == number(pnl)
    assert execution.fee <= totals.fees


@then(quoted('resta aperta una posizione di {size} "{asset}" a {price}'))
def rest_open(partial_closes: PartialCloses, size: str, asset: str, price: str) -> None:
    assert asset == partial_closes.asset
    held = partial_closes.held()
    assert held is not None
    assert (held.direction, held.size, held.entry_price) == (Direction.LONG, number(size), number(price))


@then(quoted('la decisione è non conforme con il motivo "{reason}"'))
def not_conforming(partial_closes: PartialCloses, reason: str) -> None:
    discarded = partial_closes.document(CycleStep.AGENT_DECISION)["scartate"]
    assert discarded == [{"tipo": "DiscardedDecision", "asset": partial_closes.asset, "reason": reason}]
    assert [order for order in partial_closes.exchange.sent[partial_closes.sent_before :] if order.reduce_only] == []


@then("la posizione è chiusa tutta e il ciclo registra il motivo")
def closed_whole(partial_closes: PartialCloses) -> None:
    closing = partial_closes.closing_sent()
    assert closing.size == Decimal("0.1")
    assert partial_closes.held() is None
    outcome = partial_closes.risk_outcome()
    assert outcome["tipo"] == "ApprovedClose"
    adjustments = outcome["adjustments"]
    assert isinstance(adjustments, list)
    assert [adjustment["reason"] for adjustment in adjustments] == [
        "residuo sotto il minimo dell'exchange: chiusa tutta"
    ]


@then(quoted("va a mercato la chiusura di {size} ETH"))
def rest_to_market(partial_closes: PartialCloses, limit_closing: LimitClosing, size: str) -> None:
    sent = partial_closes.exchange.sent[partial_closes.sent_before :]
    assert [(order.coin, order.is_buy, order.size, order.reduce_only) for order in sent] == [
        (LIMIT_ASSET, False, number(size), True)
    ]
    assert partial_closes.exchange.limit_cancelled == [limit_closing.the_order().id]
    assert partial_closes.waiting() == []


@then(quoted("la posizione resta aperta con {size} ETH e le sue protezioni"))
def rest_open_with_protections(partial_closes: PartialCloses, size: str) -> None:
    held = partial_closes.held()
    assert held is not None
    assert (held.direction, held.size) == (Direction.LONG, number(size))
    address = partial_closes.account.address
    placed = partial_closes.flow_cycles.platform.protection_exchange.of(address, LIMIT_ASSET)
    assert ProtectionKind.STOP_LOSS in {order.kind for order in placed}


@then("nello storico delle posizioni chiuse non entra nulla")
def nothing_in_history(partial_closes: PartialCloses) -> None:
    assert partial_closes.flow_cycles.platform.closed_positions.positions == []
    assert partial_closes.exchange.sent[partial_closes.sent_before :] == []


@then("la posizione è chiusa ed entra nello storico")
def closed_into_history(partial_closes: PartialCloses) -> None:
    assert partial_closes.held() is None
    (closed,) = partial_closes.flow_cycles.platform.closed_positions.positions
    assert (closed.asset, closed.reason) == (LIMIT_ASSET, CloseReason.AGENT)
    address = partial_closes.account.address
    assert partial_closes.flow_cycles.platform.protection_exchange.of(address, LIMIT_ASSET) == ()
