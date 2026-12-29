"""A call to the MCP server without access, refused: shared by the requirements that have a part on the MCP tools."""

from pytest_bdd import then, when

from tests.support.flow_cycles import FlowCycles
from tests.support.mcp_session import McpSession

UNAUTHENTICATED = 401


@when("un client MCP senza accesso chiede di modificare un flusso", target_fixture="refusal_status")
def unauthenticated_call(flow_cycles: FlowCycles) -> int:
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "modify_flow", "arguments": {}}}
    return McpSession(flow_cycles.platform).post("/mcp", body).status_code


@then("la richiesta è rifiutata come non autenticata")
def rejected(refusal_status: int) -> None:
    assert refusal_status == UNAUTHENTICATED
