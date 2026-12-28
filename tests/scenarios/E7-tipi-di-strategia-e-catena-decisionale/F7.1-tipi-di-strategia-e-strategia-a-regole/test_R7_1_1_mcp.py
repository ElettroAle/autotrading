"""The scenarios of R7.1.1 that the MCP server realizes: the tools create and read the flows with their kind of
strategy, with the rules and the errors of the dashboard, reached by the client of the SDK over Streamable HTTP on the
use cases of the API built with the fake adapters (ADR tipo-di-strategia-e-forza-relativa-deterministica).
"""

from dataclasses import dataclass, field
from decimal import Decimal

import pytest
from mcp.types import CallToolResult
from pytest_bdd import given, parsers, scenarios, then, when

from tests.support.api_session import ApiSession
from tests.support.classic_strategy_steps import PRESET, RELATIVE_STRENGTH, classic_platform, create_classic
from tests.support.flow_steps import provider_key_registered
from tests.support.flows import OPENROUTER_MODEL, account_id_of
from tests.support.json_values import json_at, json_object
from tests.support.mcp_session import McpSession, body_of
from tests.support.platform import Platform
from tests.support.steps import quoted

scenarios(
    "E7-tipi-di-strategia-e-catena-decisionale/F7.1-tipi-di-strategia-e-strategia-a-regole/R7.1.1-tipo-di-strategia-del-flusso/mcp/R7.1.1-tipo-di-strategia-del-flusso.feature"
)

KINDS = {"Classica": "classica", "Discrezionale": "discrezionale"}


@dataclass
class Session:
    """The platform of anna, the MCP server and the API in front of it, and what each answered."""

    platform: Platform = field(default_factory=classic_platform)
    user: str = "anna"
    account: str = "test-1"
    result: CallToolResult | None = None
    api_problem: dict[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.mcp = McpSession(self.platform)
        self.api = ApiSession(self.platform)

    def creation(self, name: str, **parts: object) -> dict[str, object]:
        return {
            "account_id": str(account_id_of(self.platform, self.user, self.account)),
            "allocated_capital": "100",
            "name": name,
            "assets": ["BTC", "ETH"],
            "max_leverage": 3,
            "max_margin_exposure_percent": "10",
            **parts,
        }

    def call(self, tool: str, arguments: dict[str, object]) -> CallToolResult:
        self.result = self.mcp.call_as(self.user, tool, arguments)
        return self.result

    def body(self) -> dict[str, object]:
        assert self.result is not None
        assert not self.result.is_error, body_of(self.result)
        return body_of(self.result)

    def problem(self) -> dict[str, object]:
        assert self.result is not None
        assert self.result.is_error, body_of(self.result)
        return body_of(self.result)


@pytest.fixture
def session() -> Session:
    return Session()


@given(parsers.re(r'^che "(?P<user>[^"]+)" ha il conto simulato "(?P<account>[^"]+)" con (?P<balance>\d+) di saldo$'))
def simulated_account(session: Session, user: str, account: str, balance: str) -> None:
    account_id_of(session.platform, user, account, Decimal(balance))
    session.user, session.account = user, account


@given(quoted('che il flusso "{flow}" ha la strategia "Forza relativa" partita dalla configurazione "{preset}"'))
def flow_from_preset(session: Session, flow: str, preset: str) -> None:
    created = create_classic(session.platform, session.user, flow, {"forti": "1", "deboli": "1"}, preset=preset)
    assert created.configuration.assigned_classic_strategy is not None


@when(quoted('"{user}" crea con gli strumenti MCP il flusso "{flow}" senza indicare il tipo'))
def create_without_kind(session: Session, user: str, flow: str) -> None:
    provider_key_registered(session.platform, user, "openrouter")
    session.call("create_flow", {"flow": session.creation(flow, model=OPENROUTER_MODEL)})


@when(
    quoted(
        '"{user}" crea con gli strumenti MCP il flusso "{flow}" di tipo "{kind}" con la strategia "Forza relativa" e '
        "{strong} forti"
    )
)
def create_classic_with_strong(session: Session, user: str, flow: str, kind: str, strong: str) -> None:
    creation = session.creation(
        flow,
        strategy_kind=KINDS[kind],
        classic_strategy=RELATIVE_STRENGTH,
        strategy_parameters={"forti": strong},
    )
    session.call("create_flow", {"flow": creation})
    session.api_problem = session.api.post_as(user, "/flows", creation).json()


@when(quoted('"{user}" legge "{flow}" con gli strumenti MCP'))
def read_flow(session: Session, user: str, flow: str) -> None:
    [found] = [each for each in session.platform.flows.flows if each.name.value == flow]
    assert user == session.user
    session.call("get_flow", {"flow_id": str(found.id.value)})


@then(quoted('"{flow}" è un flusso discrezionale'))
def discretionary(session: Session, flow: str) -> None:
    body = session.body()
    assert (body["name"], body["strategy_kind"], body["classic_strategy"]) == (flow, "discrezionale", None)
    assert json_at(body, "model", "name") == OPENROUTER_MODEL


@then("la creazione è rifiutata con lo stesso motivo della dashboard")
def refused_as_the_dashboard(session: Session) -> None:
    problem = session.problem()
    assert (problem["detail"], problem["field"]) == ("da 0 a 20", "strategy_parameters.forti")
    assert (session.api_problem["detail"], session.api_problem["field"]) == (problem["detail"], problem["field"])
    assert session.platform.flows.flows == []


@then(quoted('la risposta riporta tipo "{kind}", strategia "{strategy}", i parametri e la configurazione di partenza'))
def kind_strategy_and_preset(session: Session, kind: str, strategy: str) -> None:
    body = session.body()
    classic = json_object(body["classic_strategy"])
    assert (body["strategy_kind"], classic["name"], classic["preset"]) == (KINDS[kind], strategy, PRESET)
    assert json_at(classic, "parameters", "forti") == "1"
    assert classic["modified"] is True
    assert body["model"] is None
