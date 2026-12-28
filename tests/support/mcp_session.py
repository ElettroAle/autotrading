"""The MCP server of a test in memory, reached by the client of the SDK over Streamable HTTP. A client connects as any
client does: it registers itself, or comes with its metadata document, the user consents on the page of the server and
logs in on the Entra of the test, and the client redeems the code for a token of the server (ADR
server-di-autorizzazione-mcp-con-il-proxy-oauth-di-fastmcp).
"""

import base64
import hashlib
import json
import re
import secrets
from collections.abc import Awaitable, Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from typing import cast
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import anyio
import httpx2
from fastmcp.server.auth import cimd
from fastmcp.server.auth.oauth_proxy import proxy
from key_value.aio.stores.memory import MemoryStore
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult, Tool
from starlette.applications import Starlette

from autotrading.adapters.inbound.mcp.access import TenantTokenVerifier
from autotrading.adapters.inbound.mcp.authorization import McpAccess, authorization_server_of
from autotrading.adapters.inbound.mcp.server import create_mcp_application
from autotrading.adapters.inbound.mcp.use_cases import McpUseCases
from autotrading.application.tenancy.ports import LoginEndpoints
from autotrading.application.tenancy.resolve_tenant import ResolveTenantUseCase
from autotrading.bootstrap import mcp_use_cases
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.support.directory import Person
from tests.support.entra_login import ClientDocuments, EntraLogin
from tests.support.identity_provider import AUTHORIZATION_URL, SCOPE, TOKEN_URL, IdentityProvider
from tests.support.platform import Platform

USER_ROLE = "Utente"
VERSION = "1.0.0"
ORIGIN = "https://mcp.example.test"
PUBLIC_URL = f"{ORIGIN}/mcp"
METADATA_URL = f"{ORIGIN}/.well-known/oauth-protected-resource/mcp"
AUTHORIZATION_METADATA_URL = f"{ORIGIN}/.well-known/oauth-authorization-server/mcp"
# The public client of Entra the server logs the users in with.
ENTRA_CLIENT_ID = "autotrading-mcp-test"
ACCESS = McpAccess(PUBLIC_URL, SCOPE, ENTRA_CLIENT_ID, LoginEndpoints(AUTHORIZATION_URL, TOKEN_URL))
AUTHORIZATION_KEY = "k" * 48
# Where a client on the computer of the user receives the code.
CLIENT_REDIRECT = "http://localhost:33418/callback"
INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}},
}
# What a tool on credentials would be named or described with, in English or in Italian.
CREDENTIAL_WORDS = re.compile(r"credential|credenzial|secret|segret|password|api_key|private|privat|chiav|\bkeys?\b")
JSON_AND_EVENTS = {"Accept": "application/json, text/event-stream"}
CSRF_TOKEN = re.compile(r'name="csrf_token" value="([^"]+)"')


@dataclass(frozen=True, slots=True)
class Authorization:
    """How a login of a client ended: the token of the server, or where the client was sent back without one."""

    access_token: str | None
    client_redirect: str


class McpSession:
    def __init__(self, platform: Platform, identity_provider: IdentityProvider | None = None) -> None:
        self._platform = platform
        self.identity_provider = identity_provider or IdentityProvider()
        self.entra = EntraLogin(self.identity_provider, ENTRA_CLIENT_ID)
        self.client_documents = ClientDocuments()
        # The state of the authorization server outlives each server of the test, as the volume outlives a release.
        self._state = MemoryStore()
        self._tokens: dict[tuple[str, frozenset[str]], str] = {}

    def application(self) -> Starlette:
        """A new server on the same platform: the SDK runs the manager of the sessions of a server only once."""
        platform = self._platform
        verifier = TenantTokenVerifier(self.identity_provider.verifier(), ResolveTenantUseCase(platform.tenants), SCOPE)
        return self.server_of(verifier, mcp_use_cases(platform.for_tenant))

    def server_of(self, verifier: TenantTokenVerifier, for_tenant: Callable[[TenantId], McpUseCases]) -> Starlette:
        authorization = authorization_server_of(ACCESS, verifier, self._state, AUTHORIZATION_KEY)
        return cast(Starlette, create_mcp_application(VERSION, ACCESS, authorization, for_tenant))

    def person_of(self, user: str, roles: tuple[str, ...]) -> Person:
        person = self._platform.directory.person(user)
        person.roles.update(roles)
        return person

    def token_of(self, user: str, *, roles: tuple[str, ...] = (USER_ROLE,)) -> str:
        """The token of the server a client of the user holds after her login, the same until her roles change."""
        person = self.person_of(user, roles)
        held = (user, frozenset(person.roles))
        if held not in self._tokens:
            token = self.authorize(person).access_token
            assert token is not None
            self._tokens[held] = token
        return self._tokens[held]

    def authorize(
        self, person: Person, *, client_id: str | None = None, consents: bool = True, **entra_claims: object
    ) -> Authorization:
        """A client that knows only the address of the server: it registers itself unless it comes with the address
        of its metadata document, then the person consents, or not, and logs in on Entra."""

        async def login(client: httpx2.AsyncClient) -> Authorization:
            identifier = client_id or await self._registered(client)
            verifier = secrets.token_urlsafe(48)
            authorize = await client.get(
                "/mcp/authorize",
                params={
                    "response_type": "code",
                    "client_id": identifier,
                    "redirect_uri": CLIENT_REDIRECT,
                    "code_challenge": _challenge_of(verifier),
                    "code_challenge_method": "S256",
                    "state": "client-state",
                    "scope": SCOPE,
                    "resource": PUBLIC_URL,
                },
            )
            consent = _location_of(authorize)
            page = await client.get(consent)
            csrf = CSRF_TOKEN.search(page.text)
            assert csrf is not None, page.text
            answer = await client.post(
                consent,
                data={
                    "txn_id": parse_qs(urlsplit(consent).query)["txn_id"][0],
                    "csrf_token": csrf[1],
                    "submit": "true",
                    "action": "approve" if consents else "deny",
                },
            )
            if not consents:
                return Authorization(None, _location_of(answer))
            back = await client.get(self.entra.logged_in(person, _location_of(answer), **entra_claims))
            client_redirect = _location_of(back)
            code = parse_qs(urlsplit(client_redirect).query)["code"][0]
            token = await client.post(
                "/mcp/token",
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": CLIENT_REDIRECT,
                    "client_id": identifier,
                    "code_verifier": verifier,
                },
            )
            assert token.status_code == 200, token.text
            return Authorization(str(token.json()["access_token"]), client_redirect)

        return anyio.run(self._served, login)

    def call_as(self, user: str, tool: str, arguments: Mapping[str, object] | None = None) -> CallToolResult:
        return self.call_with(self.token_of(user), tool, arguments)

    def call_with(self, token: str, tool: str, arguments: Mapping[str, object] | None = None) -> CallToolResult:
        async def call(session: ClientSession) -> CallToolResult:
            result = await session.call_tool(tool, dict(arguments or {}))
            assert isinstance(result, CallToolResult), result
            return result

        return self._connected(token, call)

    def tools_as(self, user: str) -> list[Tool]:
        async def listed(session: ClientSession) -> list[Tool]:
            return (await session.list_tools()).tools

        return self._connected(self.token_of(user), listed)

    def post(self, path: str, body: object, headers: dict[str, str] | None = None) -> httpx2.Response:
        """A plain HTTP request to the server, as a client that does not or cannot authenticate sends it."""

        async def sent(client: httpx2.AsyncClient) -> httpx2.Response:
            return await client.post(path, json=body, headers={**JSON_AND_EVENTS, **(headers or {})})

        return anyio.run(self._served, sent)

    def get(self, path: str, headers: dict[str, str] | None = None) -> httpx2.Response:
        async def read(client: httpx2.AsyncClient) -> httpx2.Response:
            return await client.get(path, headers=headers or {})

        return anyio.run(self._served, read)

    async def _registered(self, client: httpx2.AsyncClient) -> str:
        """The client follows the metadata from the address of the server to the registration and registers itself."""
        resource = (await client.get(METADATA_URL)).json()
        [issuer] = resource["authorization_servers"]
        assert f"{issuer}" == PUBLIC_URL, resource
        server = (await client.get(AUTHORIZATION_METADATA_URL)).json()
        registration = await client.post(
            server["registration_endpoint"],
            json={
                "redirect_uris": [CLIENT_REDIRECT],
                "client_name": "Client mai visto",
                "token_endpoint_auth_method": "none",
                "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"],
            },
        )
        assert registration.status_code == 201, registration.text
        return str(registration.json()["client_id"])

    def _connected[T](self, token: str, use: Callable[[ClientSession], Awaitable[T]]) -> T:
        async def run(client: httpx2.AsyncClient) -> T:
            client.headers["Authorization"] = f"Bearer {token}"
            async with (
                streamable_http_client(PUBLIC_URL, http_client=client) as (read, write),
                ClientSession(read, write) as session,
            ):
                await session.initialize()
                return await use(session)

        return anyio.run(self._served, run)

    async def _served[T](self, use: Callable[[httpx2.AsyncClient], Awaitable[T]]) -> T:
        application = self.application()
        with self._outside_world():
            async with (
                application.router.lifespan_context(application),
                httpx2.AsyncClient(transport=httpx2.ASGITransport(app=application), base_url=ORIGIN) as client,
            ):
                return await use(client)

    @contextmanager
    def _outside_world(self) -> Iterator[None]:
        """Entra and the web of the clients, which the server reaches over the network, answer from the test."""
        with (
            patch.object(proxy, "AsyncOAuth2Client", self.entra),
            patch.object(cimd, "ssrf_safe_fetch_response", self.client_documents),
        ):
            yield


def _challenge_of(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")


def _location_of(response: httpx2.Response) -> str:
    assert response.status_code in {302, 303, 307}, (response.status_code, response.text)
    return response.headers["location"]


def body_of(result: CallToolResult) -> dict[str, object]:
    """The structured result of a tool, or the problem of an error result, read from its text."""
    if result.structured_content is not None:
        return dict(result.structured_content)
    (content,) = result.content
    loaded: dict[str, object] = json.loads(getattr(content, "text", ""))
    return loaded


def credential_exposures(tools: list[Tool]) -> list[tuple[str, str]]:
    """Every name, description or field of a tool that speaks of credentials, keys or secrets, with its tool."""
    return [
        (tool.name, text)
        for tool in tools
        for text in (
            tool.name,
            tool.description or "",
            *schema_names(tool.input_schema),
            *schema_names(tool.output_schema),
        )
        if CREDENTIAL_WORDS.search(text.lower())
    ]


def schema_names(schema: dict[str, object] | None) -> list[str]:
    """Every property a JSON schema names, at any depth."""
    if not isinstance(schema, dict):
        return []
    names: list[str] = []
    for key, value in schema.items():
        if key == "properties" and isinstance(value, dict):
            names.extend(value)
        if isinstance(value, dict):
            names.extend(schema_names(value))
        if isinstance(value, list):
            names.extend(name for item in value for name in schema_names(item))
    return names
