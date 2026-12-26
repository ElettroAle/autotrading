"""The authorization server the MCP clients meet: the OAuth proxy of FastMCP in front of the directory, under the path
of the server (ADR server-di-autorizzazione-mcp-con-il-proxy-oauth-di-fastmcp), with its state encrypted on a volume
(ADR stato-del-proxy-oauth-cifrato-su-un-volume).
"""

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from fastmcp.server.auth.jwt_issuer import derive_jwt_key
from fastmcp.server.auth.oauth_proxy import OAuthProxy
from key_value.aio.protocols import AsyncKeyValue
from key_value.aio.stores.filetree import (
    FileTreeStore,
    FileTreeV1CollectionSanitizationStrategy,
    FileTreeV1KeySanitizationStrategy,
)
from key_value.aio.wrappers.encryption import FernetEncryptionWrapper

from autotrading.adapters.inbound.mcp.access import TenantTokenVerifier
from autotrading.application.tenancy.ports import LoginEndpoints

# Where the directory sends the person back after the login: the only redirect of the client of the directory.
CALLBACK_PATH = "/auth/callback"
# The refresh token of the directory lets the server renew the token behind a client without a new login.
OFFLINE_ACCESS = "offline_access"
# The same key signs the tokens and encrypts the state, each through its own derivation.
SIGNING_SALT = "autotrading-mcp-authorization-signing"
STATE_SALT = "autotrading-mcp-authorization-state"
# Registration asks for no identity: a client that obtains no token for this long is forgotten, so the volume does not
# keep every registration forever. Each token renews it.
REGISTRATION_LIFETIME_SECONDS = 30 * 24 * 60 * 60


@dataclass(frozen=True, slots=True)
class McpAccess:
    """The public address of the server, the scope of the platform, and the client and the login endpoints of the
    directory the server logs the users in with."""

    public_url: str
    scope: str
    client_id: str
    login: LoginEndpoints


def encrypted_state(directory: Path, key: str) -> AsyncKeyValue:
    """The state of the authorization server in files of the directory, each encrypted: a copy of the volume without the
    key shows no token. A state the key does not open is a state that does not exist, so a new key only asks the
    clients to log in again."""
    files = FileTreeStore(
        data_directory=directory,
        key_sanitization_strategy=FileTreeV1KeySanitizationStrategy(directory),
        collection_sanitization_strategy=FileTreeV1CollectionSanitizationStrategy(directory),
    )
    return FernetEncryptionWrapper(files, source_material=key, salt=STATE_SALT, raise_on_decryption_error=False)


def authorization_server_of(
    access: McpAccess, verifier: TenantTokenVerifier, state: AsyncKeyValue, key: str
) -> OAuthProxy:
    """Clients register themselves or come with their metadata document, the user consents on the page of the server
    and logs in on the directory with its public client and PKCE; the client gets a token of the server, behind which
    the token of the directory is verified at every request."""
    return OAuthProxy(
        upstream_authorization_endpoint=access.login.authorization_url,
        upstream_token_endpoint=access.login.token_url,
        upstream_client_id=access.client_id,
        token_verifier=verifier,
        base_url=access.public_url,
        resource_base_url=_origin_of(access.public_url),
        redirect_path=CALLBACK_PATH,
        # The directory picks the audience of its token from the scope of the API, not from the address of the server.
        forward_resource=False,
        extra_authorize_params={"scope": f"{access.scope} {OFFLINE_ACCESS}"},
        client_storage=state,
        jwt_signing_key=derive_jwt_key(high_entropy_material=key, salt=SIGNING_SALT),
        require_authorization_consent=True,
        enable_cimd=True,
        client_registration_ttl_seconds=REGISTRATION_LIFETIME_SECONDS,
    )


def _origin_of(url: str) -> str:
    address = urlsplit(url)
    return f"{address.scheme}://{address.netloc}"
