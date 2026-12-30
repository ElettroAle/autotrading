"""R6.3.6: an agent with the MCP access of the user chooses the margin of an account, reached by the client of the SDK
over Streamable HTTP, on the use cases of the API built with the fake adapters.
"""

from dataclasses import dataclass
from decimal import Decimal

import httpx2
import pytest
from pytest_bdd import given, scenarios, then, when

from autotrading.domain.margin_mode import MarginMode
from tests.support.json_values import json_objects
from tests.support.mcp_session import McpSession, body_of
from tests.support.platform import Platform
from tests.support.simulated_exchange_steps import register_simulated, simulated_account_of

scenarios(
    "E6-piattaforma-e-operativita/F6.3-strumenti-di-prova/R6.3.6-margine-in-comune-tra-le-posizioni-di-un-conto/mcp/R6.3.6-margine-in-comune-tra-le-posizioni-di-un-conto.feature"
)

USER = "anna"
TOOL = "set_account_margin_mode"


@dataclass
class Session:
    """The platform behind the MCP server, and the answer to a client without access."""

    platform: Platform
    mcp: McpSession
    refusal: httpx2.Response | None = None

    def arguments(self) -> dict[str, object]:
        account = simulated_account_of(self.platform, USER)
        return {"account_id": str(account.id.value), "margin_mode": MarginMode.CROSS.value}


@pytest.fixture
def session() -> Session:
    platform = Platform()
    platform.offers_simulated_exchange()
    return Session(platform, McpSession(platform))


@given("un conto dell'utente senza posizioni aperte né ordini in attesa")
def idle_account(session: Session) -> None:
    register_simulated(session.platform, USER, Decimal(1000))


@when("un agente sceglie il margine in comune con lo strumento del margine del conto")
def agent_chooses(session: Session) -> None:
    result = session.mcp.call_as(USER, TOOL, session.arguments())

    assert not result.is_error, body_of(result)


@when("un client MCP senza accesso cambia il margine del conto")
def client_without_access(session: Session) -> None:
    call = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/call",
        "params": {"name": TOOL, "arguments": session.arguments()},
    }
    session.refusal = session.mcp.post("/mcp", call)


@then("la lettura dei conti dell'agente riporta il margine in comune")
def listed_in_common(session: Session) -> None:
    [listed] = json_objects(body_of(session.mcp.call_as(USER, "list_accounts"))["accounts"])

    assert listed["margin_mode"] == "cross"


@then("la richiesta è rifiutata")
def refused(session: Session) -> None:
    assert session.refusal is not None
    assert session.refusal.status_code == 401


@then("il margine del conto resta quello di prima")
def margin_unchanged(session: Session) -> None:
    assert simulated_account_of(session.platform, USER).margin_mode is MarginMode.ISOLATED
