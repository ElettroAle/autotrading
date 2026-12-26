from dataclasses import dataclass, field

from autotrading.adapters.configuration.errors import InvalidConfigurationError
from autotrading.adapters.configuration.source import ConfigurationSource

PUBLIC_URL = "MCP_PUBLIC_URL"
CLIENT_ID = "MCP_CLIENT_ID"
AUTHORIZATION_KEY = "MCP_AUTHORIZATION_KEY"
AUTHORIZATION_KEY_FILE = f"{AUTHORIZATION_KEY}_FILE"
AUTHORIZATION_DIRECTORY = "MCP_AUTHORIZATION_DIRECTORY"
SECURE_SCHEME = "https://"
# The key signs the tokens of the server and encrypts its state: as many characters as the other secrets the machine
# generates hold, so the key is never guessed (ADR stato-del-proxy-oauth-cifrato-su-un-volume).
SHORTEST_AUTHORIZATION_KEY = 32


@dataclass(frozen=True, slots=True)
class _McpSettings:
    version: str
    public_url: str
    scope: str
    client_id: str
    authorization_directory: str
    authorization_key: str = field(repr=False)


def _mcp_settings_of(source: ConfigurationSource) -> _McpSettings:
    """The public address of the server, the resource its metadata declare and the root of its OAuth addresses, is
    HTTPS, public with Tailscale Funnel; the scope is that of the API (ADR 0016); the client of the directory the server
    logs the users in with, and the key and the directory of the state of its authorization server (ADR
    server-di-autorizzazione-mcp-con-il-proxy-oauth-di-fastmcp, ADR stato-del-proxy-oauth-cifrato-su-un-volume).
    """
    public_url = source.value(PUBLIC_URL)
    if not public_url.startswith(SECURE_SCHEME):
        raise InvalidConfigurationError(PUBLIC_URL)
    authorization_key = source.secret(AUTHORIZATION_KEY)
    if len(authorization_key) < SHORTEST_AUTHORIZATION_KEY:
        raise InvalidConfigurationError(AUTHORIZATION_KEY_FILE)
    return _McpSettings(
        source.value("APP_VERSION"),
        public_url,
        source.value("AUTH_SCOPE"),
        source.value(CLIENT_ID),
        source.value(AUTHORIZATION_DIRECTORY),
        authorization_key,
    )
