"""R1.1.10: the readings of the MCP server show the quota of a flow on a shared asset and, of the account, the net
position with the quota of each flow (ADR quote-leggibili-da-dashboard-api-e-mcp).
"""

from dataclasses import dataclass, field
from decimal import Decimal

import pytest
from pytest_bdd import given, scenarios, then, when

from autotrading.application.flows.change_flow_status import ChangeFlowStatusCommand
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_action import FlowAction
from tests.support.flows import scenario_catalog
from tests.support.lifecycle_steps import Lifecycle, add_flow
from tests.support.mcp_session import McpSession, body_of
from tests.support.platform import Platform
from tests.support.shared_positions import ASSET, SharedPositions

scenarios(
    "E1-flussi-autonomi/F1.1-flussi-di-trading/R1.1.10-piu-flussi-sullo-stesso-asset/mcp/R1.1.10-piu-flussi-sullo-stesso-asset.feature"
)

USER = "anna"


@dataclass
class Readings:
    """Two flows of one account sharing SOL, the MCP server in front of the platform and what its tools answered."""

    platform: Platform = field(default_factory=Platform)
    flows: list[Flow] = field(default_factory=list)
    flow_state: dict[str, object] = field(default_factory=dict)
    account_state: dict[str, object] = field(default_factory=dict)
    refusal_status: int = 0
    asked: int = 0

    def __post_init__(self) -> None:
        self.platform.model_catalog = scenario_catalog()
        self.mcp = McpSession(self.platform)

    def read(self, tool: str, arguments: dict[str, object]) -> dict[str, object]:
        result = self.mcp.call_as(USER, tool, arguments)
        assert not result.is_error, body_of(result)
        return body_of(result)


@pytest.fixture
def readings() -> Readings:
    return Readings()


@given("due flussi con quote sullo stesso asset")
def two_flows_with_quotas(readings: Readings) -> None:
    platform = readings.platform
    positions = SharedPositions(platform)
    for name, value in (("alfa", Decimal(100)), ("beta", Decimal(50))):
        flow = add_flow(platform, Lifecycle(), USER, name, assets=(ASSET,))
        platform.use_cases_of(USER).change_flow_status.execute(ChangeFlowStatusCommand(flow.id, FlowAction.START))
        positions.opens(flow, value)
        readings.flows.append(flow)
    # The API reads the account through the worker: what the exchange shows of it after the orders.
    (shown,) = platform.activity_reader.activities.values()
    platform.account_activity.activities[readings.flows[0].assigned_account_id] = shown


@when("l'utente o un agente legge lo stato di un flusso e quello del conto")
def reads_flow_and_account(readings: Readings) -> None:
    alfa = readings.flows[0]
    readings.flow_state = readings.read("read_flow_state", {"flow_id": str(alfa.id.value)})
    readings.account_state = readings.read("read_account_state", {"account_id": str(alfa.assigned_account_id)})


@then("il flusso mostra la sua quota e il conto la posizione complessiva con le quote di ogni flusso")
def sees_quotas(readings: Readings) -> None:
    (position,) = _listed(readings.flow_state, "positions")
    assert (position["asset"], position["side"], position["shared"]) == (ASSET, "long", True)
    assert _amount(position, "size") == 1
    (shared,) = _listed(readings.account_state, "shared_assets")
    assert (shared["asset"], shared["side"], _amount(shared, "size")) == (ASSET, "long", Decimal("1.5"))
    quotas = _listed(shared, "quotas")
    alfa, beta = readings.flows
    assert [(each["flow_id"], each["flow_name"], each["side"], _amount(each, "size")) for each in quotas] == [
        (str(alfa.id.value), "alfa", "long", Decimal(1)),
        (str(beta.id.value), "beta", "long", Decimal("0.5")),
    ]


@when("un client MCP senza accesso legge lo stato di un conto")
def reads_without_access(readings: Readings) -> None:
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "read_account_state"}}
    readings.refusal_status = readings.mcp.post("/mcp", body).status_code


@then("la richiesta è rifiutata senza leggere nulla")
def refused(readings: Readings) -> None:
    assert readings.refusal_status == 401
    assert readings.platform.account_activity.read == []


def _listed(body: dict[str, object], name: str) -> list[dict[str, object]]:
    items = body[name]
    assert isinstance(items, list)
    return items


def _amount(body: dict[str, object], name: str) -> Decimal:
    return Decimal(str(body[name]))
