"""R6.6.3: an agent with the MCP access of the user creates a simulated account, reached by the client of the SDK over
Streamable HTTP, on the use cases of the API built with the fake adapters: the registration is the one of the
dashboard, with no credentials (ADR strumento-mcp-per-il-conto-simulato).
"""

from dataclasses import dataclass, field
from decimal import Decimal

import httpx2
import pytest
from mcp.types import CallToolResult, Tool
from pytest_bdd import given, parsers, scenarios, then, when

from autotrading.application.accounts.read_account_state import ReadAccountStateCommand
from autotrading.application.accounts.register_account import RegisterAccountCommand
from tests.fakes.simulated_exchange import CURRENCY, SIMULATED
from tests.support.flow_cycles import FlowCycles
from tests.support.flows import OPENROUTER_MODEL
from tests.support.json_values import json_objects, json_text
from tests.support.mcp_session import McpSession, body_of, credential_exposures
from tests.support.platform import HYPERLIQUID
from tests.support.steps import quoted

scenarios(
    "E6-piattaforma-e-operativita/F6.6-server-mcp/R6.6.3-conto-simulato-creato-da-un-agente-via-mcp/mcp/R6.6.3-conto-simulato-creato-da-un-agente-via-mcp.feature"
)

TOOL = "create_simulated_account"
A_NAME = "Simulato studio 7"
A_BALANCE = "8000"
CALLING = 'un agente con l\'accesso MCP di "{user}" chiama "{tool}" con nome'


@dataclass
class Session:
    """The platform of the users with the models a flow may choose, the MCP server in front of it, who called last and
    what the client got."""

    flow_cycles: FlowCycles = field(default_factory=FlowCycles)
    user: str = ""
    funded_exchange: str = ""
    results: dict[str, CallToolResult] = field(default_factory=dict)
    tools: list[Tool] = field(default_factory=list)
    refusal: httpx2.Response | None = None

    def __post_init__(self) -> None:
        self.platform = self.flow_cycles.platform
        self.mcp = McpSession(self.platform)

    def call_as(self, user: str, tool: str, arguments: dict[str, object]) -> CallToolResult:
        self.user = user
        self.results[tool] = self.mcp.call_as(user, tool, arguments)
        return self.results[tool]

    def create_as(self, user: str, name: str, exchange: str, balance: str) -> CallToolResult:
        return self.call_as(user, TOOL, {"name": name, "exchange": exchange, "virtual_balance": balance})

    def body(self, tool: str = TOOL) -> dict[str, object]:
        result = self.results[tool]
        assert not result.is_error, body_of(result)
        return body_of(result)

    def problem(self) -> dict[str, object]:
        result = self.results[TOOL]
        assert result.is_error, body_of(result)
        return body_of(result)

    def listed_names_of(self, user: str) -> list[str]:
        listed = json_objects(body_of(self.mcp.call_as(user, "list_accounts"))["accounts"])
        return [json_text(account["name"]) for account in listed]

    def names_of(self, user: str) -> list[str]:
        return [account.name.value for account in self.platform.accounts_of(user)]


@pytest.fixture
def session() -> Session:
    return Session()


# Given


@given(quoted('che l\'utente "{user}" ha il ruolo Utente'))
def user_with_role(session: Session, user: str) -> None:
    session.mcp.token_of(user)


@given("che l'installazione offre l'exchange simulato, che tiene un saldo virtuale")
def simulated_exchange_offered(session: Session) -> None:
    session.platform.offers_simulated_exchange()


@given(
    quoted(
        'che un agente con l\'accesso MCP di "{user}" ha creato il conto simulato "{name}" con saldo virtuale '
        '"{balance}"'
    )
)
def account_created(session: Session, user: str, name: str, balance: str) -> None:
    session.create_as(user, name, SIMULATED, balance)

    assert session.body()["name"] == name


@given(quoted('che "{user}" ha già un conto di nome "{name}"'))
def name_taken(session: Session, user: str, name: str) -> None:
    session.platform.register_account(user, RegisterAccountCommand(name, SIMULATED, {}, None, Decimal(1000)))


@given("che l'installazione offre un exchange che muove fondi e chiede credenziali")
def funded_exchange_offered(session: Session) -> None:
    assert session.platform.exchanges[HYPERLIQUID].credential_fields()
    session.funded_exchange = HYPERLIQUID


# When


# The name of a scenario may be empty: a quoted placeholder never is.
@when(
    parsers.re(
        r"""^un agente con l'accesso MCP di "(?P<user>[^"]+)" chiama "(?P<tool>[^"]+)" con nome "(?P<name>[^"]*)", """
        r"""l'exchange simulato e saldo virtuale "(?P<balance>[^"]+)"$"""
    )
)
def agent_creates_on_the_simulated_exchange(session: Session, user: str, tool: str, name: str, balance: str) -> None:
    assert tool == TOOL
    session.create_as(user, name, SIMULATED, balance)


@when(quoted(CALLING + ' "{name}", quell\'exchange e saldo virtuale "{balance}"'))
def agent_creates_on_the_funded_exchange(session: Session, user: str, tool: str, name: str, balance: str) -> None:
    assert tool == TOOL
    session.create_as(user, name, session.funded_exchange, balance)


@when(quoted(CALLING + ' "{name}", l\'exchange "{exchange}" e saldo virtuale "{balance}"'))
def agent_creates_on_a_named_exchange(  # noqa: PLR0917 - one argument per value of the step
    session: Session, user: str, tool: str, name: str, exchange: str, balance: str
) -> None:
    assert tool == TOOL
    session.create_as(user, name, exchange, balance)


@when(quoted('l\'agente chiama "{tool}" su quel conto con capitale "{capital}"'))
def agent_creates_a_flow(session: Session, tool: str, capital: str) -> None:
    session.flow_cycles.register_key(session.platform.tenant_of(session.user), OPENROUTER_MODEL.partition("/")[0])
    creation = {
        "account_id": session.body()["id"],
        "allocated_capital": capital,
        "name": "studio",
        "assets": ["BTC"],
        "model": OPENROUTER_MODEL,
        "max_leverage": 3,
        "max_margin_exposure_percent": "10",
    }
    session.call_as(session.user, tool, {"flow": creation})


@when(quoted("un client con l'accesso MCP di \"{user}\" legge l'elenco degli strumenti"))
def tools_listed(session: Session, user: str) -> None:
    session.tools = session.mcp.tools_as(user)


@when(quoted('un agente con un token senza il ruolo Utente chiama "{tool}"'))
def agent_without_role(session: Session, tool: str) -> None:
    token = session.mcp.token_of("ospite", roles=())
    arguments = {"name": A_NAME, "exchange": SIMULATED, "virtual_balance": A_BALANCE}
    call = {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": tool, "arguments": arguments}}
    session.refusal = session.mcp.post("/mcp", call, {"Authorization": f"Bearer {token}"})


# Then


@then(
    quoted(
        "lo strumento risponde con l'identificativo del conto, il nome \"{name}\", l'exchange simulato e il saldo "
        '"{balance}" con la sua valuta'
    )
)
def answered_with_the_account(session: Session, name: str, balance: str) -> None:
    created = session.platform.account_named(session.user, name)

    assert session.body() == {
        "id": str(created.id.value),
        "name": name,
        "exchange": SIMULATED,
        "balance": balance,
        "currency": CURRENCY,
    }


@then(quoted('"list_accounts" con l\'accesso MCP di "{user}" contiene il conto "{name}"'))
def listed_for(session: Session, user: str, name: str) -> None:
    assert name in session.listed_names_of(user)


@then(quoted('lo stato del conto "{name}" ha saldo "{balance}"'))
def state_with_balance(session: Session, name: str, balance: str) -> None:
    account = session.platform.account_named(session.user, name)
    state = session.platform.use_cases_of(session.user).read_account_state.execute(ReadAccountStateCommand(account.id))

    assert state.balance.amount == Decimal(balance)


@then(quoted('il flusso è creato sul conto "{name}"'))
def flow_created_on(session: Session, name: str) -> None:
    account = session.platform.account_named(session.user, name)
    [flow] = session.platform.flows.flows

    assert session.body("create_flow")["account_id"] == str(account.id.value)
    assert flow.account_id == account.id.value


@then(quoted('"list_accounts" con l\'accesso MCP di "{user}" non contiene il conto "{name}"'))
def not_listed_for(session: Session, user: str, name: str) -> None:
    assert session.body()["name"] == name
    assert name not in session.listed_names_of(user)


@then(parsers.re(r'^lo strumento risponde con un errore (?P<status>\d+) col motivo "(?P<reason>[^"]+)"$'))
def refused_with_the_reason(session: Session, status: str, reason: str) -> None:
    problem = session.problem()

    assert (problem["status"], problem["detail"]) == (int(status), reason)


@then(quoted('"{user}" ha un solo conto di nome "{name}"'))
def one_account_named(session: Session, user: str, name: str) -> None:
    assert session.names_of(user).count(name) == 1


@then(parsers.parse("lo strumento risponde con un errore {status:d} che dice che il nome del conto è obbligatorio"))
def refused_for_the_missing_name(session: Session, status: int) -> None:
    problem = session.problem()

    assert problem["status"] == status
    assert problem["detail"] == "nome obbligatorio"


@then(quoted('"{user}" non ha conti'))
def no_accounts_of(session: Session, user: str) -> None:
    assert session.names_of(user) == []


@then(quoted('"{tool}" ha i soli parametri "{first}", "{second}" e "{third}"'))
def only_parameters(session: Session, tool: str, first: str, second: str, third: str) -> None:
    [found] = [each for each in session.tools if each.name == tool]

    assert set(found.input_schema["properties"]) == {first, second, third}


@then("nessuno strumento nomina credenziali, chiavi o segreti")
def no_tool_names_credentials(session: Session) -> None:
    assert session.tools
    assert credential_exposures(session.tools) == []


@then(parsers.parse("la chiamata è rifiutata con {status:d}"))
def call_refused(session: Session, status: int) -> None:
    assert session.refusal is not None
    assert session.refusal.status_code == status


@then("nessun conto è creato")
def no_account_created(session: Session) -> None:
    assert session.platform.accounts.accounts == []
