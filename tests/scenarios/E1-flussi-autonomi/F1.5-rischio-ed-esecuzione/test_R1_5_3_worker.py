"""Decisions incoherent with the state of the flow (R1.5.3).

The rule of Bug 782 runs on the cycles the worker runs, ADR aperture-controllate-dopo-le-chiusure-del-ciclo: in a cycle
with an approved close the openings are checked after the closes are executed, on the liquidity read again. The account
of the exchange follows every order the scenario sends, so the reconciliations of the cycle read what the orders did.
"""

import json
from dataclasses import replace
from decimal import Decimal

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from autotrading.domain.flows.cycle_record import CycleOutcome
from autotrading.domain.flows.cycle_step import CycleStep
from autotrading.domain.flows.risk_limits import RiskLimits
from autotrading.domain.italian_text import money_text
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.market_order import MarketOrder
from tests.support.flow_cycles import FlowCycles
from tests.support.mirrored_account import MirroredAccount
from tests.support.risk_steps import *  # noqa: F403 - the steps of the risk check, shared by the features
from tests.support.steps import quoted

scenarios(
    "E1-flussi-autonomi/F1.5-rischio-ed-esecuzione/R1.5.3-decisioni-incoerenti/worker/R1.5.3-decisioni-incoerenti.feature"
)

USER, FLOW_CURRENCY = "anna", "USDC"
# One price for every asset and no fees: the margin of a position is its value, a close frees exactly its margin.
PRICE = Decimal(10)
# A position of the flow on this asset keeps the margin the scenario does not name, so the money of the flow is enough
# for every opening the scenarios ask for.
KEPT_ASSET = "BTC"
ASSETS = ("NEAR", "SOL", "ETH", KEPT_ASSET)
FUNDS = Decimal(3000)
ACCOUNT_BALANCE = Decimal(10000)
CLOSING_REFUSED = "Reduce only order would increase position"
WHOLE = r"(?P<{}>\d+)"


def opening(asset: str, margin: Decimal, funds: Decimal) -> dict[str, object]:
    return {
        "asset": asset,
        "azione": "apri",
        "direzione": "long",
        "quota": float(margin / funds),
        "leva": 1,
        "obiettivo": None,
        "stop": None,
        "invalidazione": None,
        "confidenza": 70,
        "ragionamento": "rotazione",
    }


def closing(asset: str) -> dict[str, object]:
    return {"asset": asset, "azione": "chiudi", "confidenza": 70, "ragionamento": "rotazione"}


class ClosesFirst:
    """The flow of the scenario, its account kept by its orders, and the cycles that run it."""

    def __init__(self) -> None:
        self.cycles = FlowCycles()
        self.account = MirroredAccount(self.cycles, PRICE)
        self.account.balance = ACCOUNT_BALANCE
        self.liquidity = Decimal(0)
        self.sent_before = 0
        exchange = self.cycles.platform.order_exchange
        exchange.fill_at = (PRICE, Decimal(0))
        exchange.realized_on_close = Decimal(0)
        for asset in ASSETS:
            exchange.markets[asset] = Market(asset, 10, 2, PRICE, Decimal(10))
            self.cycles.limits.set(asset, market_price=PRICE)

    def add_flow(self, flow: str, liquidity: Decimal) -> None:
        self.cycles.add_flow(USER, flow, assets=ASSETS)
        # The account has margin for every flow on it: the liquidity is the flow's own.
        self.cycles.platform.hyperliquid.accept(self.cycles.credentials_of(flow), amount=ACCOUNT_BALANCE)
        self.allocate(flow, FUNDS)
        self.account.follow(flow)
        self.liquidity = liquidity

    def allocate(self, flow: str, capital: Decimal) -> None:
        self.cycles.reconfigure(
            flow,
            lambda configuration: replace(
                configuration, allocated_capital=capital, risk_limits=RiskLimits(10, Decimal(100))
            ),
        )

    def open_before(self, flow: str, asset: str, freed: Decimal) -> None:
        """The flow opened the position in the cycle before, with its own order, beside the one that keeps the rest of
        its margin: the liquidity is what the scenario names, and the money is enough for every opening asked.
        """
        kept = FUNDS - self.liquidity - freed
        self.allocate(flow, freed + kept)
        self.answer(opening(asset, freed, freed + kept), opening(KEPT_ASSET, kept, freed + kept))
        self.cycles.run(flow, "10:00")
        assert self.account.held(asset) is not None
        assert self.account.held(KEPT_ASSET) is not None
        self.allocate(flow, FUNDS)

    def answer(self, *decisions: dict[str, object]) -> None:
        self.cycles.model.text = json.dumps({"decisioni": list(decisions)})

    def decide(self, flow: str, *decisions: dict[str, object]) -> None:
        self.answer(*decisions)
        self.sent_before = len(self.cycles.platform.order_exchange.sent)
        self.cycles.run(flow, "10:15")

    def sent_in_cycle(self) -> list[MarketOrder]:
        return self.cycles.platform.order_exchange.sent[self.sent_before :]

    def document(self, step: CycleStep) -> dict[str, object]:
        document = self.cycles.last_record(self.account.flow).document(step)
        assert document is not None
        return dict(document)

    def checked_first(self, asset: str) -> dict[str, object]:
        return _of_asset(self.document(CycleStep.RISK_CHECK)["esiti"], asset)

    def checked_after_closes(self) -> list[object]:
        outcomes = self.document(CycleStep.ORDER_EXECUTION).get("aperture_dopo_le_chiusure", [])
        assert isinstance(outcomes, list)
        return outcomes

    def final_outcome(self, asset: str) -> dict[str, object]:
        """The outcome of the second check for an opening checked after the closes, of the first one otherwise."""
        after = [outcome for outcome in self.checked_after_closes() if _asset_of(outcome) == asset]
        return _of_asset(after, asset) if after else self.checked_first(asset)

    def checked_liquidity(self, asset: str) -> Decimal:
        liquidity = self.document(CycleStep.ORDER_EXECUTION)["liquidita_controllata"]
        assert isinstance(liquidity, dict)
        return Decimal(str(liquidity[asset]))

    def recorded_orders(self) -> list[dict[str, object]]:
        orders = self.document(CycleStep.ORDER_EXECUTION)["risultato"]
        assert isinstance(orders, list)
        return [order for order in orders if isinstance(order, dict)]

    def opening_sent(self, asset: str) -> bool:
        return any(order.coin == asset and not order.reduce_only for order in self.sent_in_cycle())


def _asset_of(outcome: object) -> object:
    assert isinstance(outcome, dict)
    return outcome["asset"]


def _of_asset(outcomes: object, asset: str) -> dict[str, object]:
    assert isinstance(outcomes, list)
    [outcome] = [outcome for outcome in outcomes if _asset_of(outcome) == asset]
    assert isinstance(outcome, dict)
    return outcome


def _market_order(order: dict[str, object]) -> dict[str, object]:
    request = order["request"]
    assert isinstance(request, dict)
    market_order = request["market_order"]
    assert isinstance(market_order, dict)
    return market_order


def _position_in_record(orders: list[dict[str, object]], asset: str, *, reduce_only: bool) -> int:
    [index] = [
        index
        for index, order in enumerate(orders)
        if order.get("tipo") == "Order"
        and _market_order(order)["coin"] == asset
        and _market_order(order)["reduce_only"] is reduce_only
    ]
    return index


@pytest.fixture
def closes_first() -> ClosesFirst:
    return ClosesFirst()


# Given


@given(parsers.re(r'^che il flusso "(?P<flow>[^"]+)" ha liquidità disponibile (?P<liquidity>\d+)$'))
def flow_with_liquidity(closes_first: ClosesFirst, flow: str, liquidity: str) -> None:
    closes_first.add_flow(flow, Decimal(liquidity))


@given(quoted('che "{flow}" ha una posizione long su "{asset}" la cui chiusura libera {freed}'))
def position_freeing(closes_first: ClosesFirst, flow: str, asset: str, freed: str) -> None:
    closes_first.open_before(flow, asset, Decimal(freed))


@given(quoted('che l\'exchange rifiuta la chiusura di "{asset}"'))
def closing_refused(closes_first: ClosesFirst, asset: str) -> None:
    closes_first.cycles.platform.order_exchange.closing_rejections[asset] = CLOSING_REFUSED


# When


@when(
    parsers.re(
        r'^l\'agente di "(?P<flow>[^"]+)" decide nello stesso ciclo di chiudere "(?P<closed>[^"]+)" e di aprire '
        rf'"(?P<opened>[^"]+)" con margine {WHOLE.format("margin")}$'
    )
)
def rotation(closes_first: ClosesFirst, flow: str, closed: str, opened: str, margin: str) -> None:
    closes_first.decide(flow, closing(closed), opening(opened, Decimal(margin), FUNDS))


@when(
    parsers.re(
        r'^l\'agente di "(?P<flow>[^"]+)" decide prima di aprire "(?P<opened>[^"]+)" con margine '
        rf'{WHOLE.format("margin")} e poi di chiudere "(?P<closed>[^"]+)"$'
    )
)
def opening_then_closing(closes_first: ClosesFirst, flow: str, opened: str, margin: str, closed: str) -> None:
    closes_first.decide(flow, opening(opened, Decimal(margin), FUNDS), closing(closed))


@when(
    parsers.re(
        r'^l\'agente di "(?P<flow>[^"]+)" decide nello stesso ciclo di chiudere "(?P<closed>[^"]+)", di aprire '
        rf'"(?P<first>[^"]+)" con margine {WHOLE.format("first_margin")} e di aprire "(?P<second>[^"]+)" con margine '
        rf"{WHOLE.format('second_margin')}$"
    )
)
def closing_and_two_openings(  # noqa: PLR0917 - one argument per value of the step
    closes_first: ClosesFirst, flow: str, closed: str, first: str, first_margin: str, second: str, second_margin: str
) -> None:
    closes_first.decide(
        flow,
        closing(closed),
        opening(first, Decimal(first_margin), FUNDS),
        opening(second, Decimal(second_margin), FUNDS),
    )


@when(
    parsers.re(
        rf'^l\'agente di "(?P<flow>[^"]+)" decide di aprire "(?P<opened>[^"]+)" con margine {WHOLE.format("margin")}$'
    )
)
def only_opening(closes_first: ClosesFirst, flow: str, opened: str, margin: str) -> None:
    closes_first.decide(flow, opening(opened, Decimal(margin), FUNDS))


# Then


@then(quoted('la chiusura di "{closed}" è eseguita prima del controllo dell\'apertura di "{opened}"'))
def closed_before_check(closes_first: ClosesFirst, closed: str, opened: str) -> None:
    assert closes_first.checked_first(opened)["tipo"] == "DeferredOpening"
    assert closes_first.account.held(closed) is None
    # Checked on the liquidity the close freed: the state was read again after it.
    assert closes_first.checked_liquidity(opened) > closes_first.liquidity


@then(quoted('l\'apertura di "{asset}" è approvata ed eseguita nello stesso ciclo'))
def approved_in_cycle(closes_first: ClosesFirst, asset: str) -> None:
    assert closes_first.final_outcome(asset)["tipo"] == "ApprovedOpening"
    assert closes_first.opening_sent(asset)
    assert closes_first.account.held(asset) is not None


@then(quoted('l\'apertura di "{asset}" è approvata ed eseguita'))
def approved(closes_first: ClosesFirst, asset: str) -> None:
    assert closes_first.final_outcome(asset)["tipo"] == "ApprovedOpening"
    assert closes_first.account.held(asset) is not None


@then(quoted('la chiusura di "{asset}" è eseguita'))
def closed(closes_first: ClosesFirst, asset: str) -> None:
    assert any(order.coin == asset and order.reduce_only for order in closes_first.sent_in_cycle())
    assert closes_first.account.held(asset) is None


@then(
    parsers.re(
        r'^l\'apertura di "(?P<asset>[^"]+)" è bloccata con il motivo "(?P<motive>[^"]+)" e la liquidità residua '
        rf"{WHOLE.format('liquidity')}$"
    )
)
def opening_blocked(closes_first: ClosesFirst, asset: str, motive: str, liquidity: str) -> None:
    outcome = closes_first.final_outcome(asset)
    assert outcome["tipo"] == "BlockedDecision"
    assert outcome["reason"] == f"{motive}: {money_text(Decimal(liquidity))} {FLOW_CURRENCY}"
    assert not closes_first.opening_sent(asset)


@then("il ciclo registra la chiusura rifiutata e prosegue")
def refused_closing_recorded(closes_first: ClosesFirst) -> None:
    record = closes_first.cycles.last_record(closes_first.account.flow)
    assert record.outcome is CycleOutcome.COMPLETED
    assert CycleStep.RECORD_CYCLE in record.steps
    refused = [
        order
        for order in closes_first.recorded_orders()
        if order.get("tipo") == "Order" and order["status"] != "eseguito"
    ]
    assert [_market_order(order)["coin"] for order in refused] == ["NEAR"]


@then(
    quoted('la registrazione del ciclo riporta la chiusura di "{closed}" eseguita prima dell\'apertura di "{opened}"')
)
def recorded_closing_first(closes_first: ClosesFirst, closed: str, opened: str) -> None:
    orders = closes_first.recorded_orders()
    closing_index = _position_in_record(orders, closed, reduce_only=True)
    opening_index = _position_in_record(orders, opened, reduce_only=False)
    assert closing_index < opening_index
    assert orders[closing_index]["status"] == orders[opening_index]["status"] == "eseguito"


@then(quoted('riporta la liquidità con cui l\'apertura di "{asset}" è stata controllata: {liquidity}'))
def recorded_liquidity(closes_first: ClosesFirst, asset: str, liquidity: str) -> None:
    assert closes_first.checked_liquidity(asset) == Decimal(liquidity)
