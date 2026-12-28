"""R6.6.4: an agent with the MCP access of the user reads the state of an account, the operations of a flow and the
sources, and closes a position, reached by the client of the SDK over Streamable HTTP, on the use cases of the API
built with the fake adapters and the simulated exchange in memory (ADR
strumenti-mcp-per-conti-operazioni-fonti-e-chiusura).
"""

from dataclasses import dataclass, field, replace
from datetime import timedelta
from decimal import Decimal

import httpx2
import pytest
from mcp.types import CallToolResult, Tool
from pytest_bdd import given, parsers, scenarios, then, when

from autotrading.application.flows.record_account_executions import RecordAccountExecutionsCommand
from autotrading.domain.accounts.account import Account
from autotrading.domain.flows.flow import Flow
from tests.fakes.sources import FakeSentimentAdapter
from tests.support.api_session import ApiSession
from tests.support.flows import a_configuration, a_flow
from tests.support.json_values import json_array, json_at, json_object, json_objects, json_text
from tests.support.ledger_rows import NOON, an_execution, record
from tests.support.mcp_session import McpSession, body_of, credential_exposures
from tests.support.platform import Platform
from tests.support.simulated_exchange_steps import book_of, open_long, register_simulated
from tests.support.source_keys import API_KEY
from tests.support.steps import quoted

scenarios(
    "E6-piattaforma-e-operativita/F6.6-server-mcp/R6.6.4-conti-operazioni-fonti-e-chiusura-via-mcp/mcp/R6.6.4-conti-operazioni-fonti-e-chiusura-via-mcp.feature"
)

OPERATIONS = "list_flow_operations"
SOURCE = "sentiment"
FREE_ADAPTER = "alternative.me"
PAID_ADAPTER = "LunarCrush"
AGENT = 'un agente con l\'accesso MCP di "{user}" chiama "{tool}"'
POSITION_AMOUNTS = ("size", "entry_price", "mark_price", "unrealized_pnl")
EXECUTION_FIELDS = ("occurred_at", "asset", "side", "size", "price", "fee", "realized_pnl")
PARAMETER_FIELDS = ("name", "kind", "default", "minimum", "maximum", "description")


@dataclass
class Session:
    """The platform with the simulated exchange, the MCP server in front of it, what the client got at each call and
    what the tenant of a user held before a call of another."""

    platform: Platform = field(default_factory=Platform)
    results: list[CallToolResult] = field(default_factory=list)
    tools: list[Tool] = field(default_factory=list)
    refusal: httpx2.Response | None = None
    before: object = None

    def __post_init__(self) -> None:
        self.platform.offers_simulated_exchange()
        self.mcp = McpSession(self.platform)

    def call_as(self, user: str, tool: str, arguments: dict[str, object] | None = None) -> CallToolResult:
        self.results.append(self.mcp.call_as(user, tool, arguments))
        return self.results[-1]

    def body(self) -> dict[str, object]:
        result = self.results[-1]
        assert not result.is_error, body_of(result)
        return body_of(result)

    def problem(self) -> dict[str, object]:
        result = self.results[-1]
        assert result.is_error, body_of(result)
        return body_of(result)

    def account(self, user: str, name: str) -> Account:
        return self.platform.account_named(user, name)

    def flow(self, name: str) -> Flow:
        return next(flow for flow in self.platform.flows.flows if flow.name.value == name)

    def owner_of(self, account: str) -> str:
        [owner] = [
            person
            for person in ("anna", "bruno")
            if any(each.name.value == account for each in self.platform.accounts_of(person))
        ]
        return owner

    def executes(self, flow_name: str, *sizes: tuple[str, str]) -> None:
        """Executions of the flow in its ledger, one minute apart, each with its asset and signed size."""
        flow = self.flow(flow_name)
        executions = [
            an_execution(f"f-{minute}", Decimal(size), NOON + timedelta(minutes=minute), asset)
            for minute, (asset, size) in enumerate(sizes)
        ]
        record(self.platform, flow.assigned_account_id, flow.id, *executions)

    def held_by(self, user: str) -> object:
        """Everything of the tenant of the user a tool of these could read or change."""
        tenant_id = self.platform.tenant_of(user)
        return (
            book_of(self.platform, user),
            list(self.platform.orders_of(tenant_id).orders),
            [flow for flow in self.platform.flows.flows if flow.tenant_id == tenant_id],
            list(self.platform.accounts_of(user)),
        )


@pytest.fixture
def session() -> Session:
    return Session()


# Given


@given(quoted('che l\'utente "{user}" ha il ruolo Utente'))
def user_with_role(session: Session, user: str) -> None:
    session.mcp.token_of(user)


@given(quoted('che "{user}" ha il conto simulato "{name}" con saldo virtuale "{balance}"'))
def simulated_account(session: Session, user: str, name: str, balance: str) -> None:
    register_simulated(session.platform, user, Decimal(balance), name)


@given(quoted('che "{user}" ha il flusso "{flow}" sul conto "{account}"'))
def flow_on_account(session: Session, user: str, flow: str, account: str) -> None:
    platform = session.platform
    configuration = a_configuration(assets=("BTC", "ETH"))
    account_id = session.account(user, account).id.value
    platform.flows.flows.append(
        a_flow(platform.tenant_of(user), name=flow, account_id=account_id, configuration=configuration)
    )


@given(parsers.re(r'^che il conto "(?P<account>[^"]+)" ha una posizione long aperta su "BTC"(?: del flusso "[^"]+")?$'))
def long_open(session: Session, account: str) -> None:
    open_long(session.platform, session.owner_of(account))


@given(quoted('che il flusso "{flow}" ha eseguito un\'apertura e una chiusura su "{asset}"'))
def opened_and_closed(session: Session, flow: str, asset: str) -> None:
    session.executes(flow, (asset, "2"), (asset, "-2"))


@given(quoted('che il flusso "{flow}" ha eseguito un\'apertura su "{first}" e una su "{second}"'))
def opened_on_two_assets(session: Session, flow: str, first: str, second: str) -> None:
    session.executes(flow, (first, "2"), (second, "3"))


@given(parsers.re(r'^che il flusso "(?P<flow>[^"]+)" ha (?P<count>\d+) esecuzioni$'))
def many_executions(session: Session, flow: str, count: str) -> None:
    session.executes(flow, *(("BTC", "1") for _ in range(int(count))))


@given(
    quoted(
        "che l'installazione offre una fonte con un adapter che non chiede configurazione e uno che la chiede e che "
        '"{user}" non ha configurato'
    )
)
def source_with_two_adapters(session: Session, user: str) -> None:
    platform = session.platform
    paid = FakeSentimentAdapter(PAID_ADAPTER, configuration_fields=(API_KEY,))
    platform.source_systems = replace(platform.source_systems, sentiments=(FakeSentimentAdapter(FREE_ADAPTER), paid))

    assert platform.source_credentials.of(platform.tenant_of(user)) == []


@given(quoted('che il conto "{account}" non ha posizioni su "{coin}"'))
def no_position_on(session: Session, account: str, coin: str) -> None:
    assert book_of(session.platform, session.owner_of(account)).account.position_of(coin) is None


# When


@when(quoted(AGENT + ' sul conto "{account}"'))
def agent_reads_the_account(session: Session, user: str, tool: str, account: str) -> None:
    session.call_as(user, tool, {"account_id": str(session.account(user, account).id.value)})


@when(quoted(AGENT + ' sul flusso "{flow}"'))
def agent_reads_the_flow(session: Session, user: str, tool: str, flow: str) -> None:
    session.call_as(user, tool, {"flow_id": str(session.flow(flow).id.value)})


@when(quoted(AGENT + ' sul flusso "{flow}" con asset "{asset}"'))
def agent_reads_the_flow_by_asset(session: Session, user: str, tool: str, flow: str, asset: str) -> None:
    session.call_as(user, tool, {"flow_id": str(session.flow(flow).id.value), "filters": {"asset": asset}})


@when(quoted(AGENT + ' sul flusso "{flow}" con il riferimento di pagina "{after}"'))
def agent_reads_a_page(session: Session, user: str, tool: str, flow: str, after: str) -> None:
    session.call_as(user, tool, {"flow_id": str(session.flow(flow).id.value), "after": after})


@when(quoted(AGENT))
def agent_calls(session: Session, user: str, tool: str) -> None:
    session.call_as(user, tool)


@when(quoted(AGENT + ' sul conto "{account}" per "{coin}"'))
def agent_closes(session: Session, user: str, tool: str, account: str, coin: str) -> None:
    session.call_as(user, tool, {"account_id": str(session.account(user, account).id.value), "coin": coin})


@when(quoted(AGENT + ' sul conto "{account}" di "{owner}"'))
def agent_reaches_the_account_of_another(session: Session, user: str, tool: str, account: str, owner: str) -> None:
    session.before = session.held_by(owner)
    # FastMCP refuses an argument the tool does not declare: only the closing names the asset.
    position: dict[str, object] = {"coin": "BTC"} if tool == "close_position" else {}
    session.call_as(user, tool, {"account_id": str(session.account(owner, account).id.value)} | position)


@when(quoted(AGENT + ' sul flusso "{flow}" di "{owner}"'))
def agent_reaches_the_flow_of_another(session: Session, user: str, tool: str, flow: str, owner: str) -> None:
    session.before = session.held_by(owner)
    session.call_as(user, tool, {"flow_id": str(session.flow(flow).id.value)})


@when(quoted("un client con l'accesso MCP di \"{user}\" legge l'elenco degli strumenti"))
def tools_listed(session: Session, user: str) -> None:
    session.tools = session.mcp.tools_as(user)


@when(quoted('un agente con un token senza il ruolo Utente chiama "{tool}"'))
def agent_without_role(session: Session, tool: str) -> None:
    token = session.mcp.token_of("ospite", roles=())
    call = {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": tool, "arguments": {}}}
    session.refusal = session.mcp.post("/mcp", call, {"Authorization": f"Bearer {token}"})


# Then


@then("lo strumento risponde con saldo, margine disponibile e istante della lettura")
def answered_with_the_state(session: Session) -> None:
    state = session.body()

    assert set(json_object(state["balance"])) == set(json_object(state["available_margin"])) == {"amount", "currency"}
    assert json_text(state["read_at"]).endswith("Z")


@then(
    quoted(
        'le posizioni contengono "{coin}" con lato, dimensione, leva, prezzo d\'ingresso, prezzo corrente e PnL non '
        "realizzato"
    )
)
def positions_hold(session: Session, coin: str) -> None:
    [position] = [each for each in json_objects(session.body()["positions"]) if each["coin"] == coin]

    assert (position["side"], position["size"], position["leverage"]) == ("long", "0.002", 1)
    assert Decimal(json_text(position["entry_price"])) > 0
    assert Decimal(json_text(position["mark_price"])) > 0
    assert "unrealized_pnl" in position


@then("gli importi sono testi decimali")
def amounts_are_decimal_texts(session: Session) -> None:
    state = session.body()
    amounts = [json_at(state, "balance", "amount"), json_at(state, "available_margin", "amount")]
    amounts += [position[name] for position in json_objects(state["positions"]) for name in POSITION_AMOUNTS]

    assert all(isinstance(amount, str) for amount in amounts)
    assert all(Decimal(json_text(amount)).is_finite() for amount in amounts)


@then(
    "lo strumento risponde con le due esecuzioni dalla più recente, ognuna con istante, asset, lato, dimensione, "
    "prezzo, commissione e PnL realizzato"
)
def answered_with_two_executions(session: Session) -> None:
    newer, older = json_objects(session.body()["operations"])

    assert (newer["side"], older["side"]) == ("vendita", "acquisto")
    assert json_text(newer["occurred_at"]) > json_text(older["occurred_at"])
    assert all(row[name] is not None for row in (newer, older) for name in EXECUTION_FIELDS)


@then(parsers.parse("i totali riportano {count:d} operazioni con PnL realizzato, commissioni e funding"))
def totals_with_amounts(session: Session, count: int) -> None:
    assert session.body()["totals"] == {"count": count, "realized_pnl": "6", "fees": "0.2", "funding": "0"}


@then(quoted('lo strumento risponde con la sola esecuzione su "{asset}"'))
def answered_with_the_one_on(session: Session, asset: str) -> None:
    assert [row["asset"] for row in json_objects(session.body()["operations"])] == [asset]


@then(parsers.parse("i totali riportano {count:d} operazione"))
def totals_count(session: Session, count: int) -> None:
    assert json_at(session.body(), "totals", "count") == count


@then(parsers.parse("lo strumento risponde con {count:d} esecuzioni e il riferimento della pagina successiva"))
def answered_with_a_full_page(session: Session, count: int) -> None:
    page = session.body()

    assert len(json_array(page["operations"])) == count
    assert page["next"]


@then("chiamato di nuovo con quel riferimento risponde con l'esecuzione rimasta e nessuna pagina successiva")
def next_page_is_the_last(session: Session) -> None:
    first = session.body()
    flow_id = str(session.flow("Studio 9").id.value)

    session.call_as("anna", OPERATIONS, {"flow_id": flow_id, "after": first["next"]})

    page = session.body()
    assert (len(json_array(page["operations"])), page["next"]) == (1, None)
    assert json_text(json_at(page, "operations", 0, "occurred_at")) < json_text(
        json_at(first, "operations", -1, "occurred_at")
    )


@then(parsers.re(r'^lo strumento risponde con un errore (?P<status>\d+) col motivo "(?P<reason>[^"]+)"$'))
def refused_with_the_reason(session: Session, status: str, reason: str) -> None:
    problem = session.problem()

    assert (problem["status"], problem["detail"]) == (int(status), reason)


@then("lo strumento risponde con la fonte, la sua descrizione, i suoi parametri e i due adapter")
def answered_with_the_source(session: Session) -> None:
    [source] = json_objects(session.body()["sources"])[3:4]

    assert (source["name"], bool(source["description"])) == (SOURCE, True)
    assert isinstance(source["parameters"], list)
    assert [adapter["name"] for adapter in json_objects(source["adapters"])] == [FREE_ADAPTER, PAID_ADAPTER]


@then("ogni parametro ha nome, tipo, predefinito, minimo, massimo e descrizione")
def parameters_are_whole(session: Session) -> None:
    sources = json_objects(session.body()["sources"])
    adapters = [adapter for source in sources for adapter in json_objects(source["adapters"])]
    parameters = [each for source in sources for each in json_objects(source["parameters"])]
    parameters += [each for adapter in adapters for each in json_objects(adapter["parameters"])]

    assert parameters
    assert all(each[name] is not None and each[name] != "" for each in parameters for name in PARAMETER_FIELDS)


def adapter_named(session: Session, name: str) -> dict[str, object]:
    adapters = [each for source in json_objects(session.body()["sources"]) for each in json_objects(source["adapters"])]
    [found] = [adapter for adapter in adapters if adapter["name"] == name]
    return found


@then("l'adapter senza configurazione è attivabile")
def free_adapter_available(session: Session) -> None:
    adapter = adapter_named(session, FREE_ADAPTER)

    assert (adapter["available"], adapter["unavailable_reason"]) == (True, None)


@then("l'adapter non configurato non è attivabile e riporta il motivo")
def paid_adapter_unavailable(session: Session) -> None:
    adapter = adapter_named(session, PAID_ADAPTER)

    assert adapter["available"] is False
    assert PAID_ADAPTER in json_text(adapter["unavailable_reason"])


@then("la risposta non contiene campi di configurazione né loro valori")
def no_configuration_fields(session: Session) -> None:
    adapter = adapter_named(session, PAID_ADAPTER)
    [content] = session.results[-1].content
    text = getattr(content, "text", "")

    assert set(adapter) == {"name", "description", "parameters", "offers_history", "available", "unavailable_reason"}
    assert PAID_ADAPTER in text
    assert [word for word in (API_KEY.name, API_KEY.label, "configuration_fields", "secret") if word in text] == []


@then(
    quoted(
        "lo strumento risponde con l'esito dell'ordine eseguito: asset \"{coin}\", dimensione eseguita, prezzo medio e "
        "commissione"
    )
)
def answered_with_the_filled_order(session: Session, coin: str) -> None:
    outcome = session.body()

    assert (outcome["status"], outcome["coin"], outcome["filled_size"]) == ("eseguito", coin, "0.002")
    assert Decimal(json_text(outcome["average_price"])) > 0
    assert Decimal(json_text(outcome["fee"])) >= 0


@then(quoted('il conto "{account}" non ha più una posizione su "{coin}"'))
def position_gone(session: Session, account: str, coin: str) -> None:
    assert book_of(session.platform, session.owner_of(account)).account.position_of(coin) is None


@then(quoted('"{tool}" sul flusso "{flow}" contiene l\'esecuzione della chiusura'))
def operations_hold_the_closing(session: Session, tool: str, flow: str) -> None:
    closing = session.body()
    found = session.flow(flow)
    # The ledger takes what the exchange executed at the reconciliation of the account, as the worker runs it.
    worker = session.platform.worker_for(found.tenant_id)
    worker.record_account_executions.execute(RecordAccountExecutionsCommand(found.assigned_account_id))

    session.call_as("anna", tool, {"flow_id": str(found.id.value)})

    [sale] = [row for row in json_objects(session.body()["operations"]) if row["side"] == "vendita"]
    assert (sale["flow"], sale["asset"], sale["size"]) == (flow, closing["coin"], closing["filled_size"])
    assert Decimal(json_text(sale["price"])) == Decimal(json_text(closing["average_price"]))


@then(
    parsers.re(
        r'^lo strumento risponde con un errore (?P<status>\d+) col motivo "(?P<reason>[^"]+)", come la chiusura '
        r"dell'API$"
    )
)
def refused_as_the_api(session: Session, status: str, reason: str) -> None:
    problem = session.problem()
    [account] = session.platform.accounts_of("anna")
    coin = reason.rsplit(" ", 1)[-1]
    shown = ApiSession(session.platform).post_as("anna", f"/accounts/{account.id.value}/positions/{coin}/close")

    assert (problem["status"], problem["detail"]) == (int(status), reason)
    assert (shown.status_code, shown.json()["detail"]) == (int(status), reason)


@then("nessun ordine è inviato all'exchange")
def no_order_sent(session: Session) -> None:
    simulated = session.platform.simulated
    assert simulated is not None

    assert session.platform.orders_of(session.platform.tenant_of("anna")).orders == []
    assert simulated.fills == []
    assert session.platform.order_exchange.sent == []


@then(parsers.parse("lo strumento risponde con un errore {status:d}"))
def refused_with_status(session: Session, status: int) -> None:
    assert session.problem()["status"] == status


@then(quoted('nulla del tenant di "{user}" cambia'))
def nothing_changes(session: Session, user: str) -> None:
    assert session.before is not None
    assert session.held_by(user) == session.before


@then(quoted('l\'elenco contiene "{first}", "{second}", "{third}" e "{fourth}"'))
def tools_listed_hold(session: Session, first: str, second: str, third: str, fourth: str) -> None:
    assert {first, second, third, fourth} <= {tool.name for tool in session.tools}


@then("nessuno strumento nomina credenziali, chiavi o segreti")
def no_tool_names_credentials(session: Session) -> None:
    assert session.tools
    assert credential_exposures(session.tools) == []


@then(parsers.parse("la chiamata è rifiutata con {status:d}"))
def call_refused(session: Session, status: int) -> None:
    assert session.refusal is not None
    assert session.refusal.status_code == status
