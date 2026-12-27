"""The partial close the agent decides, on the cycles the worker runs (R5.4.1).

ADR-chiusura-parziale-in-percentuale: with the option of the flow on, the close carries the percentage of the
position, checked by the risk check on the size and the price of the position and on the exchange minimum, and the
reduce-only order takes that part of it. With the option off, a partial close of the agent is not conforming. The
account of the exchange follows every order the scenario sends, so the reconciliations of the cycle read what the orders
did and the position the flow expects stays the one on the account.
"""

import json
from dataclasses import replace
from decimal import Decimal

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from autotrading.domain.flows.cycle_step import CycleStep
from autotrading.domain.flows.risk_limits import RiskLimits
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.market_order import MarketOrder
from tests.fakes.order_exchange import FEE_RATE, FakeOrderExchangeAdapter
from tests.support.flow_cycles import FlowCycles
from tests.support.mirrored_account import MirroredAccount
from tests.support.steps import quoted

scenarios("E5-evoluzioni/F5.4-evoluzioni-operative/R5.4.1-chiusura-parziale/worker/R5.4.1-chiusura-parziale.feature")

USER = "anna"
FUNDS = Decimal(1000)
OPENING_LEVERAGE = 10
RESIDUAL_MINIMUM = Decimal(500)
OPTION_STATES = {"attiva": True, "spenta": False}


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
