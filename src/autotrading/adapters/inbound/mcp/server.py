"""The MCP server of the installation: Streamable HTTP on /mcp without session state, and the authorization server of
its clients under the same path, with the tools of the flows (ADR server-mcp-in-un-container-proprio-con-accesso-entra,
ADR server-di-autorizzazione-mcp-con-il-proxy-oauth-di-fastmcp).
"""

from collections.abc import Awaitable, Callable, MutableMapping
from urllib.parse import urlsplit

from fastmcp import FastMCP
from fastmcp.server.auth.oauth_proxy import OAuthProxy
from mcp.server.auth.json_response import PydanticJSONResponse
from mcp.types import Implementation

from autotrading.adapters.inbound.mcp.access import request_identity
from autotrading.adapters.inbound.mcp.account_tools import install_account_tools
from autotrading.adapters.inbound.mcp.authorization import McpAccess
from autotrading.adapters.inbound.mcp.notification_tools import install_notification_tools
from autotrading.adapters.inbound.mcp.operation_tools import install_operation_tools
from autotrading.adapters.inbound.mcp.position_tools import install_position_tools
from autotrading.adapters.inbound.mcp.reading_tools import install_reading_tools
from autotrading.adapters.inbound.mcp.trial_tools import install_trial_tools
from autotrading.adapters.inbound.mcp.use_cases import McpUseCases
from autotrading.domain.tenancy.tenant_id import TenantId
from autotrading.domain.tenancy.user_id import UserId

SERVER_NAME = "AutoTrading"
MCP_PATH = "/mcp"
HEALTH_PATH = "/health"
# Where the clients discover the authorization server: RFC 8414 puts the path of its issuer, /mcp, after the name.
AUTHORIZATION_METADATA_PATH = "/.well-known/oauth-authorization-server"
INSTRUCTIONS = (
    "Flussi di trading automatico dell'utente: stato, posizioni, cicli, decisioni, statistiche e classifica, e le "
    "operazioni sui flussi con le stesse regole della dashboard; stato dei conti letto dall'exchange, esecuzioni e "
    "funding di un flusso, fonti che un flusso può avere e chiusura di una posizione; prove sullo storico dei "
    "flussi. Importi e percentuali sono testi decimali."
)
# The local names the container answers on besides the public one: the healthcheck and the proxy of the machine.
LOCAL_HOSTS = ("127.0.0.1", "localhost")

type AsgiMessage = MutableMapping[str, object]
type AsgiReceive = Callable[[], Awaitable[AsgiMessage]]
type AsgiSend = Callable[[AsgiMessage], Awaitable[None]]
type McpApplication = Callable[[AsgiMessage, AsgiReceive, AsgiSend], Awaitable[None]]


def create_mcp_application(
    version: str, access: McpAccess, authorization: OAuthProxy, for_tenant: Callable[[TenantId], McpUseCases]
) -> McpApplication:
    server: FastMCP[object] = FastMCP(name=SERVER_NAME, version=version, instructions=INSTRUCTIONS, auth=authorization)

    def use_cases_of_request() -> McpUseCases:
        return for_tenant(request_identity().tenant_id)

    def user_of_request() -> UserId:
        return request_identity().user_id

    install_reading_tools(server, use_cases_of_request)
    install_operation_tools(server, use_cases_of_request)
    install_notification_tools(server, use_cases_of_request)
    install_account_tools(server, use_cases_of_request)
    install_position_tools(server, use_cases_of_request, user_of_request)
    install_trial_tools(server, use_cases_of_request)
    _publish_health(server, version)
    address = urlsplit(access.public_url)
    application = server.http_app(
        path=MCP_PATH,
        stateless_http=True,
        json_response=True,
        host_origin_protection=True,
        allowed_hosts=[address.netloc, *LOCAL_HOSTS],
        allowed_origins=[f"{address.scheme}://{address.netloc}"],
    )
    application.add_middleware(_AuthorizationUnderTheServer)
    return application


class _AuthorizationUnderTheServer:
    """Tailscale Funnel sends to the container only the path of the server and its metadata: the OAuth addresses the
    proxy declares under /mcp reach the routes it mounts at the root, and so do its RFC 8414 metadata."""

    def __init__(self, application: McpApplication) -> None:
        self._application = application

    async def __call__(self, scope: AsgiMessage, receive: AsgiReceive, send: AsgiSend) -> None:
        path = scope.get("path")
        if isinstance(path, str):
            route = _route_of(path)
            scope["path"] = route
            scope["raw_path"] = route.encode()
        await self._application(scope, receive, send)


def _route_of(path: str) -> str:
    if path == f"{AUTHORIZATION_METADATA_PATH}{MCP_PATH}":
        return AUTHORIZATION_METADATA_PATH
    if path.startswith(f"{MCP_PATH}/"):
        return path.removeprefix(MCP_PATH)
    return path


def _publish_health(server: FastMCP[object], version: str) -> None:
    async def read_health(_request: object) -> PydanticJSONResponse:
        return PydanticJSONResponse(Implementation(name=SERVER_NAME, version=version))

    server.custom_route(HEALTH_PATH, methods=["GET"], include_in_schema=False)(read_health)
