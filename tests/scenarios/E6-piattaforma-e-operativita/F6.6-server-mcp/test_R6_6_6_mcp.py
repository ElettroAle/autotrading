"""R6.6.6: any MCP client connects with the address of the server and the Entra access of the user. The server is the
authorization server of its clients, the OAuth proxy of FastMCP in front of the Entra of the test (ADR
server-di-autorizzazione-mcp-con-il-proxy-oauth-di-fastmcp); the client of the SDK reads the flows with the token it
got.
"""

from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest
from pytest_bdd import given, scenarios, then, when

from autotrading.domain.tenancy.user_id import UserId
from tests.support.entra_login import EXPIRED_AT
from tests.support.flow_cycles import FlowCycles
from tests.support.json_values import json_objects
from tests.support.mcp_session import (
    AUTHORIZATION_METADATA_URL,
    CLIENT_REDIRECT,
    METADATA_URL,
    PUBLIC_URL,
    USER_ROLE,
    Authorization,
    McpSession,
    body_of,
)
from tests.support.steps import quoted

scenarios(
    "E6-piattaforma-e-operativita/F6.6-server-mcp/R6.6.6-collegamento-di-qualunque-client-mcp/mcp/R6.6.6-collegamento-di-qualunque-client-mcp.feature"
)

# The address of the metadata document of a client, its identifier too.
CLIENT_DOCUMENT = "https://client.example.test/oauth/client.json"
LIST_FLOWS = {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "list_flows", "arguments": {}}}
JSON_AND_EVENTS = {"Accept": "application/json, text/event-stream"}


@dataclass
class Session:
    flow_cycles: FlowCycles = field(default_factory=FlowCycles)
    client_id: str | None = None
    authorization: Authorization | None = None
    refused: list[httpx2.Response] = field(default_factory=list)
    person: str = ""

    def __post_init__(self) -> None:
        self.mcp = McpSession(self.flow_cycles.platform)

    def authorize(self, user: str, roles: tuple[str, ...], *, consents: bool = True) -> Authorization:
        self.person = user
        person = self.mcp.person_of(user, roles)
        self.authorization = self.mcp.authorize(person, client_id=self.client_id, consents=consents)
        return self.authorization

    def token(self) -> str:
        assert self.authorization is not None
        assert self.authorization.access_token is not None, self.authorization
        return self.authorization.access_token


@pytest.fixture
def session() -> Session:
    return Session()


@given(quoted('che "{user}" ha il flusso "{name}"'))
def flow_of_the_user(session: Session, user: str, name: str) -> None:
    session.flow_cycles.add_flow(user, name, assets=("BTC",))


@given("un client MCP mai collegato che conosce solo l'indirizzo del server")
def client_never_seen(session: Session) -> None:
    session.client_id = None


@given("un client MCP che si presenta con l'indirizzo del proprio documento di metadati")
def client_with_its_document(session: Session) -> None:
    session.mcp.client_documents.publish(CLIENT_DOCUMENT, CLIENT_REDIRECT)
    session.client_id = CLIENT_DOCUMENT


@when(quoted('si registra da solo e "{user}" entra con Entra e lo autorizza'))
def registers_and_is_authorized(session: Session, user: str) -> None:
    session.authorize(user, (USER_ROLE,))


@when(quoted('"{user}" entra con Entra e lo autorizza'))
def authorized(session: Session, user: str) -> None:
    session.authorize(user, (USER_ROLE,))


@when(quoted('"{user}" entra con Entra ma non autorizza il client'))
def not_authorized(session: Session, user: str) -> None:
    session.authorize(user, (USER_ROLE,), consents=False)


@when("una persona senza il ruolo Utente entra con Entra e autorizza il client")
def person_without_the_role(session: Session) -> None:
    session.authorize("ospite", ())
    session.refused.append(session.mcp.post("/mcp", LIST_FLOWS, {"Authorization": f"Bearer {session.token()}"}))


@when("un client chiede l'elenco dei flussi con un token scaduto o alterato")
def expired_or_altered_token(session: Session) -> None:
    person = session.mcp.person_of("anna", (USER_ROLE,))
    expired = session.mcp.authorize(person, exp=EXPIRED_AT).access_token
    valid = session.mcp.token_of("anna")
    head, payload, signature = valid.split(".")
    altered = f"{head}.{payload}.{signature[::-1]}"
    for token in (expired, altered):
        session.refused.append(session.mcp.post("/mcp", LIST_FLOWS, {"Authorization": f"Bearer {token}"}))


@then(quoted('il client riceve l\'elenco dei flussi con "{name}"'))
def flows_received(session: Session, name: str) -> None:
    result = session.mcp.call_with(session.token(), "list_flows")

    assert not result.is_error, body_of(result)
    assert [flow["name"] for flow in json_objects(body_of(result)["flows"])] == [name]


@then("il client non riceve alcun token")
def no_token(session: Session) -> None:
    assert session.authorization is not None
    sent_back = parse_qs(urlsplit(session.authorization.client_redirect).query)

    assert session.authorization.access_token is None
    assert (sent_back["error"], "code" in sent_back) == (["access_denied"], False)
    assert session.mcp.entra.logins == []


@then("il client è rifiutato come non autorizzato e nessun tenant viene creato")
def refused_without_tenant(session: Session) -> None:
    [refusal] = session.refused
    platform = session.flow_cycles.platform
    person = platform.directory.person(session.person)

    assert (refusal.status_code, refusal.json()["error"]) == (403, "insufficient_scope")
    assert platform.tenants.find_by_member(UserId(person.object_id)) is None


@then("la richiesta è rifiutata come non autenticata e il client è rimandato al login")
def refused_toward_the_login(session: Session) -> None:
    resource = session.mcp.get(METADATA_URL).json()
    server = session.mcp.get(AUTHORIZATION_METADATA_URL).json()

    assert [refusal.status_code for refusal in session.refused] == [401, 401]
    assert all(
        f'resource_metadata="{METADATA_URL}"' in refusal.headers["www-authenticate"] for refusal in session.refused
    )
    assert resource["authorization_servers"] == [PUBLIC_URL]
    assert server["authorization_endpoint"] == f"{PUBLIC_URL}/authorize"
