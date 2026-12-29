"""R7.2.7: the low volatility decides the cycle of a flow, and is chosen from the MCP tools (ADR
strategia-classica-bassa-volatilita).
"""

from dataclasses import dataclass, field
from decimal import Decimal

import pytest
from pytest_bdd import given, parsers, then, when

from autotrading.domain.flows.trade_side import TradeSide
from tests.support.classic_strategy_flows import ClassicStrategyFlows
from tests.support.flow_cycles import FlowCycles
from tests.support.mcp_session import McpSession, body_of
from tests.support.steps import quoted
from tests.support.steps_mcp_access import *  # noqa: F403 - the call without access

FLOW = "beta"
STRATEGY = "bassa_volatilita"
# From the calmest to the most agitated.
ASSETS = tuple(f"A{index}" for index in range(10))
CALM, AGITATED = list(ASSETS[:5]), list(ASSETS[5:])
PARAMETERS = {"giorni_volatilita": "30", "calmi": "5", "agitati": "5", "quota": "6", "leva": "2"}


@dataclass
class McpChoice:
    """What the MCP client read back."""

    detail: dict[str, object] = field(default_factory=dict)


@pytest.fixture(name="flow_cycles")
def flow_cycles_of_the_worker() -> FlowCycles:
    return FlowCycles()


@pytest.fixture
def classic(flow_cycles: FlowCycles) -> ClassicStrategyFlows:
    return ClassicStrategyFlows(flow_cycles)


@pytest.fixture
def choice() -> McpChoice:
    return McpChoice()


@given(
    quoted(
        'che "{user}" ha il flusso "{flow}" con la strategia "Bassa volatilità" e 10 asset con volatilità tutte diverse'
    )
)
def flow_with_the_low_volatility(classic: ClassicStrategyFlows, user: str, flow: str) -> None:
    classic.add(user, flow, ASSETS, dict(PARAMETERS), strategy=STRATEGY)
    for index, asset in enumerate(ASSETS, 1):
        classic.set_volatility(asset, Decimal(index))


@given(parsers.parse('che "{flow}" ha un long aperto sull\'asset più agitato'))
def long_on_the_most_agitated(classic: ClassicStrategyFlows, flow: str) -> None:
    classic.hold(flow, ASSETS[-1], TradeSide.LONG)


@given(parsers.parse("che la volatilità manca per {missing:d} asset"))
def volatility_missing(classic: ClassicStrategyFlows, missing: int) -> None:
    for asset in ASSETS[:missing]:
        classic.set_volatility(asset, None)


@when(quoted('"{flow}" esegue un ciclo'))
def run_cycle(classic: ClassicStrategyFlows, flow: str) -> None:
    classic.run(flow)


@then(parsers.parse('"{flow}" apre long sui 5 asset più calmi e short sui 5 più agitati'))
def opens_both_ends(classic: ClassicStrategyFlows, flow: str) -> None:
    assert flow == FLOW
    assert (sorted(classic.opened("long")), sorted(classic.opened("short"))) == (CALM, AGITATED)


@then("il ciclo non chiama alcun modello")
def no_model(flow_cycles: FlowCycles) -> None:
    assert flow_cycles.model.calls == []


@then(parsers.parse('la decisione sull\'asset più agitato è "{action}"'))
def decision_on_the_most_agitated(classic: ClassicStrategyFlows, action: str) -> None:
    assert classic.asset_decision(FLOW, ASSETS[-1])["azione"] == action


@then(parsers.parse('"{flow}" non apre posizioni'))
def opens_nothing(classic: ClassicStrategyFlows, flow: str) -> None:
    assert flow == FLOW
    assert classic.opened() == []


@then("il ciclo registra che il dato è sotto il minimo")
def minimum_data_noted(classic: ClassicStrategyFlows) -> None:
    assert "sotto il minimo" in str(classic.decision(FLOW))


@when(quoted('il client MCP di "{user}" passa "{flow}" alla strategia "{strategy}"'))
def mcp_chooses(choice: McpChoice, flow_cycles: FlowCycles, user: str, flow: str, strategy: str) -> None:
    flow_cycles.add_flow(user, flow, assets=ASSETS)
    flow_id = str(flow_cycles.flow(flow).id.value)
    session = McpSession(flow_cycles.platform)
    modification = {"strategy_kind": "classica", "classic_strategy": strategy, "strategy_parameters": {"calmi": "3"}}
    result = session.call_as(user, "modify_flow", {"flow_id": flow_id, "modification": modification})
    assert not result.is_error, result.content
    choice.detail = body_of(session.call_as(user, "get_flow", {"flow_id": flow_id}))


@then(quoted('il dettaglio di "{flow}" letto dagli strumenti riporta la strategia e i suoi parametri'))
def detail_reports_it(choice: McpChoice, flow: str) -> None:
    assert choice.detail["name"] == flow
    assert "Bassa volatilità" in str(choice.detail["classic_strategy"])
    assert "giorni_volatilita" in str(choice.detail["classic_strategy"])
