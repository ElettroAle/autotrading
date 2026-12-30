"""The scenarios of R7.1.1 that the worker realizes: the cycle of a classic flow records the decision of its strategy
instead of the reasoning of a model, with no model called (ADR tipo-di-strategia-e-forza-relativa-deterministica),
and its sources read no candles of the two timeframes (ADR flussi-classici-senza-le-serie-dei-timeframe).
"""

from dataclasses import dataclass
from decimal import Decimal

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from autotrading.domain.flows.cycle_record import CycleRecord
from autotrading.domain.flows.cycle_step import CycleStep
from tests.support.classic_strategy_flows import ClassicStrategyFlows
from tests.support.flow_cycles import FlowCycles
from tests.support.steps import quoted

scenarios(
    "E7-tipi-di-strategia-e-catena-decisionale/F7.1-tipi-di-strategia-e-strategia-a-regole/R7.1.1-tipo-di-strategia-del-flusso/worker/R7.1.1-tipo-di-strategia-del-flusso.feature"
)

ASSETS = ("BTC", "ETH", "SOL")
CHANGES = {"BTC": Decimal(12), "ETH": Decimal(-3), "SOL": Decimal(-9)}
# Shown by the pages where the confidence of a decision would be: a strategy gives none.
NO_CONFIDENCE = "—"
# The classic flow of the scenarios that do not name it.
CLASSIC_FLOW = "beta"
# The short timeframe of a cycle of 15 minutes, as the flows of the tests have, and the long one (R1.3.3).
TIMEFRAMES_OF_THE_SERIES = {"15m", "4h"}
# The candles the change over hours of the relative strength is read on.
HOURLY = "1h"


@dataclass
class Reading:
    user: str = ""
    account: str = ""
    record: CycleRecord | None = None


@pytest.fixture
def flow_cycles() -> FlowCycles:
    return FlowCycles()


@pytest.fixture
def classic(flow_cycles: FlowCycles) -> ClassicStrategyFlows:
    return ClassicStrategyFlows(flow_cycles)


@pytest.fixture
def reading() -> Reading:
    return Reading()


@given(parsers.re(r'^che "(?P<user>[^"]+)" ha il conto simulato "(?P<account>[^"]+)" con (?P<balance>\d+) di saldo$'))
def simulated_account(flow_cycles: FlowCycles, reading: Reading, user: str, account: str, balance: str) -> None:
    flow_cycles.account_of(user, account)
    tenant_id = flow_cycles.platform.tenant_of(user)
    flow_cycles.platform.hyperliquid.accept(flow_cycles.credentials[tenant_id, account], amount=Decimal(balance))
    reading.user, reading.account = user, account


@given(quoted('che il flusso "{flow}" con la strategia "Forza relativa" ha eseguito un ciclo'))
def classic_flow_ran(classic: ClassicStrategyFlows, reading: Reading, flow: str) -> None:
    add_classic_flow(classic, reading, flow)
    classic.run(flow)


def add_classic_flow(classic: ClassicStrategyFlows, reading: Reading, flow: str) -> None:
    classic.add(reading.user, flow, ASSETS, {"forti": "1", "deboli": "1"}, account=reading.account)
    for asset, change in CHANGES.items():
        classic.set_change(asset, change)


@given("un utente con un flusso con una strategia classica")
def user_with_classic_flow(classic: ClassicStrategyFlows, reading: Reading) -> None:
    add_classic_flow(classic, reading, CLASSIC_FLOW)


@when("il flusso esegue un ciclo")
def flow_runs_a_cycle(classic: ClassicStrategyFlows, reading: Reading) -> None:
    classic.run(CLASSIC_FLOW)
    reading.record = classic.flow_cycles.last_record(CLASSIC_FLOW)


@then("la fonte indicatori non legge le candele dei timeframe breve e lungo")
def no_candles_of_the_timeframes(classic: ClassicStrategyFlows) -> None:
    read = {timeframe for _, timeframe, _ in classic.flow_cycles.market.requests}
    assert HOURLY in read
    assert not read & TIMEFRAMES_OF_THE_SERIES


@then("la strategia classifica gli asset")
def strategy_ranks_the_assets(classic: ClassicStrategyFlows) -> None:
    ranks = {asset: classic.asset_decision(CLASSIC_FLOW, asset)["posto"] for asset in ASSETS}
    assert ranks == {"BTC": 1, "ETH": 2, "SOL": 3}


@when(quoted('"{user}" apre il ciclo'))
def open_cycle(classic: ClassicStrategyFlows, reading: Reading, user: str) -> None:
    assert user == reading.user
    reading.record = classic.flow_cycles.last_record("beta")


@then('il ciclo mostra "Decisione della strategia" con valori e motivo per ogni asset')
def strategy_decision_shown(reading: Reading) -> None:
    assert reading.record is not None
    document = reading.record.document(CycleStep.AGENT_DECISION)
    assert document is not None
    decision = document["decisione_della_strategia"]
    assert isinstance(decision, dict)
    assets = decision["asset"]
    assert isinstance(assets, list)
    assert [each["asset"] for each in assets] == ["BTC", "ETH", "SOL"]
    assert all(each["valore"] and each["motivo"] for each in assets)
    assert "risposta" not in document


@then("il ciclo non mostra il costo del modello")
def no_model_cost(classic: ClassicStrategyFlows, reading: Reading) -> None:
    assert reading.record is not None
    assert (reading.record.cost, reading.record.model_attempts, reading.record.call_without_usage) == (
        None,
        None,
        False,
    )
    assert classic.flow_cycles.model.calls == []


@then(quoted('le decisioni di "{flow}" hanno confidenza "{shown}"'))
def decisions_without_confidence(reading: Reading, flow: str, shown: str) -> None:
    assert reading.record is not None
    assert flow == "beta"
    assert shown == NO_CONFIDENCE
    assert reading.record.decisions
    assert {decision.confidence for decision in reading.record.decisions} == {None}
