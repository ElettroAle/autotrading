"""The scenario of R7.2.5 that the MCP server realizes: the reading of a cycle decided by the relative strength gives
the ranking, reached by the client of the SDK over Streamable HTTP on the use cases of the API built with the fake
adapters, on the platform the worker ran the cycle on (ADR tipo-di-strategia-e-forza-relativa-deterministica).
"""

from dataclasses import dataclass, field
from decimal import Decimal

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from autotrading.domain.flows.cycle_step import CycleStep
from tests.support.classic_strategy_flows import (
    CHANGE,
    RELATIVE_STRENGTH_FLOW,
    ClassicStrategyFlows,
    background_parameters,
    quoted_names,
)
from tests.support.flow_cycles import FlowCycles
from tests.support.json_values import json_at, json_objects
from tests.support.mcp_session import McpSession, body_of
from tests.support.steps import quoted

scenarios(
    "E7-tipi-di-strategia-e-catena-decisionale/F7.2-strategie-classiche/R7.2.5-forza-relativa/mcp/R7.2.5-forza-relativa.feature"
)

RANKED = [
    ("A", 1, "20", "forte", "apri"),
    ("B", 2, "10", "forte", "apri"),
    ("C", 3, "5", "neutro", "mantieni"),
    ("D", 4, "0", "neutro", "mantieni"),
    ("E", 5, "-5", "debole", "apri"),
    ("F", 6, "-15", "debole", "apri"),
]


@dataclass
class Session:
    """The flow of the background, the cycles of the worker on its platform and the cycle the client read."""

    cycles: FlowCycles = field(default_factory=FlowCycles)
    user: str = ""
    capital: Decimal = Decimal(0)
    parameters: dict[str, str | None] = field(default_factory=dict)
    cycle: dict[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.classic = ClassicStrategyFlows(self.cycles)


@pytest.fixture
def session() -> Session:
    return Session()


@given(parsers.re(RELATIVE_STRENGTH_FLOW))
def flow_with_relative_strength(  # noqa: PLR0917 - one argument per value of the step
    session: Session,
    user: str,
    flow: str,
    capital: str,
    strong: str,
    weak: str,
    quota: str,
    leverage: str,
    stop: str,
) -> None:
    assert flow == "beta"
    session.user, session.capital = user, Decimal(capital)
    session.parameters = background_parameters(strong, weak, quota, leverage, stop)


@given(parsers.re(r'^che "(?P<flow>[^"]+)" ha gli asset (?P<assets>.+) senza posizioni$'))
def flow_assets(session: Session, flow: str, assets: str) -> None:
    session.classic.add(session.user, flow, quoted_names(assets), session.parameters)
    session.classic.set_capital(flow, session.capital)


@given(parsers.re(r"^che le variazioni a 336 ore sono (?P<changes>.+)$"))
def changes_over_the_period(session: Session, changes: str) -> None:
    for match in CHANGE.finditer(changes):
        session.classic.set_change(match["asset"], Decimal(match["change"]))


@given(quoted('che "{flow}" ha eseguito un ciclo'))
def run_cycle(session: Session, flow: str) -> None:
    session.classic.run(flow)


@when(quoted('"{user}" legge il ciclo con gli strumenti MCP'))
def read_cycle(session: Session, user: str) -> None:
    record = session.cycles.last_record("beta")
    arguments = {"flow_id": str(record.flow_id), "planned_at": record.planned_at.isoformat()}
    result = McpSession(session.cycles.platform).call_as(user, "read_cycle", arguments)
    assert not result.is_error, body_of(result)
    session.cycle = body_of(result)


@then("la risposta riporta per ogni asset posto, valore, categoria, azione e motivo")
def ranking_in_the_answer(session: Session) -> None:
    documents = json_objects(session.cycle["documents"])
    [document] = [each for each in documents if each["step"] == CycleStep.AGENT_DECISION.value]
    ranked = json_objects(json_at(document, "content", "decisione_della_strategia", "asset"))
    assert [
        (each["asset"], each["posto"], each["valore"], each["categoria"], each["azione"]) for each in ranked
    ] == RANKED
    assert ranked[0]["motivo"] == "posto 1 su 6, variazione 336h +20,0%: forte, senza posizione, apre long"
