"""The exchange minimum of an opening (R1.5.4), and the quota 0 that is no opening at all (Bug 777, ADR
apertura-con-quota-zero-senza-ordine)."""

from decimal import Decimal

from pytest_bdd import given, scenarios, then, when

from autotrading.domain.flows.risk_outcome import (
    AdjustmentKind,
    ApprovedClose,
    ApprovedOpening,
    ApprovedUpdate,
    BlockedDecision,
)
from autotrading.domain.flows.trade_intent import OpenIntent, ReverseIntent
from autotrading.domain.flows.trade_side import TradeSide
from tests.support.risk_steps import *  # noqa: F403 - the steps of the risk check, shared by the features
from tests.support.risk_steps import RiskBench

scenarios(
    "E1-flussi-autonomi/F1.5-rischio-ed-esecuzione/R1.5.4-importo-minimo-dell-exchange/worker/R1.5.4-importo-minimo-dell-exchange.feature"
)

# The decision observed in the Bug 777: short, leverage 10, confidence 90, on the asset the context gives a minimum.
ASSET, LEVERAGE, CONFIDENCE_OF_THE_BUG = "BTC", 10, 90
VALUE_BELOW_MINIMUM = Decimal(6)
EXCHANGE_MINIMUM = Decimal(10)


@given("un flusso con «porta al minimo» acceso")
def bring_to_minimum_on(bench: RiskBench) -> None:
    bench.bring_to_minimum = True


@given("un flusso con una posizione aperta su un asset")
def position_on_an_asset(bench: RiskBench) -> None:
    # With "porta al minimo" on a quota 0 used to be raised to the minimum: the case in which the Bug shows.
    bench.bring_to_minimum = True
    bench.open_assets.add(ASSET)


@when("l'agente decide un'apertura con quota 0")
def agent_opens_with_quota_zero(bench: RiskBench) -> None:
    bench.intents.append(OpenIntent(ASSET, TradeSide.SHORT, Decimal(0), LEVERAGE, CONFIDENCE_OF_THE_BUG))
    bench.check()


@when("l'agente decide un'inversione con quota 0 su quell'asset")
def agent_reverses_with_quota_zero(bench: RiskBench) -> None:
    bench.intents.append(ReverseIntent(ASSET, Decimal(0), LEVERAGE, CONFIDENCE_OF_THE_BUG))
    bench.check()
    bench.check_reopenings()


@when("l'agente decide un'apertura con una quota maggiore di 0 il cui valore è sotto il minimo dell'exchange")
def agent_opens_below_minimum(bench: RiskBench) -> None:
    bench.open_with_value(ASSET, VALUE_BELOW_MINIMUM)
    bench.check()


@then("nessun ordine viene inviato")
def no_order_sent(bench: RiskBench) -> None:
    """Only an approved outcome becomes an order (R1.5.5)."""
    assert not [
        outcome for outcome in bench.outcomes if isinstance(outcome, ApprovedOpening | ApprovedClose | ApprovedUpdate)
    ]


@then("il ciclo registra la decisione come non eseguita con il motivo «quota 0: nessuna apertura»")
def recorded_as_not_executed(bench: RiskBench) -> None:
    assert bench.outcomes == (BlockedDecision(ASSET, "quota 0: nessuna apertura"),)


@then("la posizione aperta viene chiusa")
def open_position_closed(bench: RiskBench) -> None:
    closing = bench.outcome_of(ASSET)
    assert isinstance(closing, ApprovedClose)
    assert closing.reopening is not None


@then("nessuna posizione nuova viene aperta")
def no_new_position(bench: RiskBench) -> None:
    assert bench.reopening_outcomes == (BlockedDecision(ASSET, "quota 0: nessuna apertura"),)


@then("l'apertura è portata al minimo dell'exchange come oggi")
def brought_to_minimum(bench: RiskBench) -> None:
    opening = bench.opening(ASSET)
    assert opening.value == EXCHANGE_MINIMUM
    assert [(item.kind, item.before, item.after, item.reason) for item in opening.adjustments] == [
        (AdjustmentKind.VALUE, VALUE_BELOW_MINIMUM, EXCHANGE_MINIMUM, "portata al minimo dell'exchange")
    ]
