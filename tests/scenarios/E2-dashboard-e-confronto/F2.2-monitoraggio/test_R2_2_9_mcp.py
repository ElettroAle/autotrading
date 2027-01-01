"""R2.2.9: an agent reads the total of an account from the MCP server, on the use case of the API (ADR
vista-complessiva-del-conto-come-lettura-dalle-letture-registrate).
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
    "E2-dashboard-e-confronto/F2.2-monitoraggio/R2.2.9-vista-complessiva-del-conto/mcp/R2.2.9-vista-complessiva-del-conto.feature"
)

USER = "anna"


@dataclass
class Reading:
    """Two flows of one account holding SOL, the MCP server in front of the platform and what its tool answered."""

    platform: Platform = field(default_factory=Platform)
    flows: list[Flow] = field(default_factory=list)
    total: dict[str, object] = field(default_factory=dict)
    refusal_status: int = 0
    # The readings of the account made while the flows were set up, before the request under test.
    read_before: int = 0

    def __post_init__(self) -> None:
        self.platform.model_catalog = scenario_catalog()
        self.mcp = McpSession(self.platform)


@pytest.fixture
def reading() -> Reading:
    return Reading()


@given("un conto con due flussi")
def an_account_with_two_flows(reading: Reading) -> None:
    platform = reading.platform
    positions = SharedPositions(platform)
    for name, value in (("alfa", Decimal(100)), ("beta", Decimal(50))):
        flow = add_flow(platform, Lifecycle(), USER, name, assets=(ASSET,))
        platform.use_cases_of(USER).change_flow_status.execute(ChangeFlowStatusCommand(flow.id, FlowAction.START))
        positions.opens(flow, value)
        reading.flows.append(flow)
    # The API reads the account through the worker: what the exchange shows of it after the orders.
    (shown,) = platform.activity_reader.activities.values()
    platform.account_activity.activities[reading.flows[0].assigned_account_id] = shown


@when("un agente chiede la vista complessiva del conto")
def asks_the_total(reading: Reading) -> None:
    arguments = {"account_id": str(reading.flows[0].assigned_account_id)}
    result = reading.mcp.call_as(USER, "read_account_total", arguments)
    assert not result.is_error, body_of(result)
    reading.total = body_of(result)


@then("riceve totale, flussi e posizioni per asset con le quote")
def receives_the_total(reading: Reading) -> None:
    flows = _listed(reading.total, "flows")
    assert [each["flow_name"] for each in flows] == ["alfa", "beta"]
    assert _amount(reading.total, "value") == sum(_amount(each, "value") for each in flows)
    (asset,) = _listed(reading.total, "assets")
    assert (asset["asset"], asset["side"], _amount(asset, "size")) == (ASSET, "long", Decimal("1.5"))
    quotas = _listed(asset, "quotas")
    assert [(each["flow_name"], _amount(each, "size")) for each in quotas] == [
        ("alfa", Decimal(1)),
        ("beta", Decimal("0.5")),
    ]
    assert all({"entry_price", "stop_price", "unrealized_pnl"} <= each.keys() for each in quotas)


@when("un client MCP senza accesso chiede la vista complessiva del conto")
def asks_without_access(reading: Reading) -> None:
    reading.read_before = len(reading.platform.account_activity.read)
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "read_account_total"}}
    reading.refusal_status = reading.mcp.post("/mcp", body).status_code


@then("la richiesta è rifiutata senza leggere nulla")
def refused(reading: Reading) -> None:
    assert reading.refusal_status == 401
    assert len(reading.platform.account_activity.read) == reading.read_before


def _listed(body: dict[str, object], name: str) -> list[dict[str, object]]:
    items = body[name]
    assert isinstance(items, list)
    return items


def _amount(body: dict[str, object], name: str) -> Decimal:
    return Decimal(str(body[name]))
