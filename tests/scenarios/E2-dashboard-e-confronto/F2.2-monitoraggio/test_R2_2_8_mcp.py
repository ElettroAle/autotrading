"""R2.2.8: an agent with the MCP access of the user reads the detailed equity curve, reached by the client of the SDK
over Streamable HTTP, on the use cases of the API built with the fake adapters (ADR
curva-dell-equity-dettagliata-con-i-cicli-marcati).
"""

from decimal import Decimal

import pytest
from mcp.types import CallToolResult
from pytest_bdd import scenarios, then, when

from autotrading.domain.flows.equity_reading import EquityReading
from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from tests.fakes.equity_readings import InMemoryEquityReadingRepositoryAdapter
from tests.fakes.equity_snapshots import InMemoryEquitySnapshotRepositoryAdapter
from tests.support.flow_cycles import FlowCycles, at
from tests.support.json_values import json_objects
from tests.support.mcp_session import McpSession, body_of
from tests.support.steps_mcp_access import *  # noqa: F403 - the refusal of a call without access, shared

scenarios(
    "E2-dashboard-e-confronto/F2.2-monitoraggio/R2.2.8-equity-curve-piu-granulare/mcp/R2.2.8-equity-curve-piu-granulare.feature"
)


@pytest.fixture
def flow_cycles() -> FlowCycles:
    return FlowCycles()


@when("un client MCP autenticato legge l'equity curve di un flusso", target_fixture="curve")
def reads_the_curve(flow_cycles: FlowCycles) -> CallToolResult:
    flow = flow_cycles.add_flow("anna", "alfa", assets=("BTC",), started="09:00")
    platform = flow_cycles.platform
    cycle = EquitySnapshot(flow.id.value, at("10:00"), Decimal(300), *(Decimal(0),) * 4)
    InMemoryEquitySnapshotRepositoryAdapter(platform.equity_snapshots, flow.tenant_id).record(cycle)
    value = EquityReading(flow.id.value, at("10:05"), Decimal(302))
    InMemoryEquityReadingRepositoryAdapter(platform.equity_readings, flow.tenant_id).record((value,))
    platform.now = flow_cycles.clock.current = at("10:10")
    return McpSession(platform).call_as("anna", "read_flow_equity", {"flow_id": str(flow.id.value)})


@then("riceve i punti, con indicato quali sono di un ciclo")
def the_points_say_their_cycle(curve: CallToolResult) -> None:
    assert not curve.is_error, body_of(curve)
    points = json_objects(body_of(curve)["points"])
    assert [(point["equity"], point["cycle"]) for point in points][1:] == [("302", False)]
    assert points[0]["cycle"] is True


@when("un client MCP senza accesso legge l'equity curve di un flusso", target_fixture="refusal_status")
def reads_without_access(flow_cycles: FlowCycles) -> int:
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "read_flow_equity", "arguments": {}}}
    return McpSession(flow_cycles.platform).post("/mcp", body).status_code
