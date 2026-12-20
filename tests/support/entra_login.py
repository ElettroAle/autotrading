"""What the authorization server of the MCP server meets outside itself in a test: the login of Entra, which gives a
code to the person who logs in and redeems it for a token of the identity provider of the test, and the web where the
clients publish their metadata documents.
"""

import json
import secrets
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlencode, urlsplit

from fastmcp.server.auth.ssrf import SSRFFetchResponse

from tests.support.directory import Person
from tests.support.identity_provider import AUTHORIZATION_URL, LIFETIME_SECONDS, SCOPE, TOKEN_URL, IdentityProvider

# A token of Entra whose time is over: the server verifies it at every request and refuses it.
EXPIRED_AT = 1


@dataclass
class EntraLogin:
    """The login page and the token endpoint of Entra for the public client of the MCP server."""

    identity_provider: IdentityProvider
    client_id: str
    logins: list[str] = field(default_factory=list)
    _tokens_by_code: dict[str, str] = field(default_factory=dict)

    def logged_in(self, person: Person, authorization_url: str, **claims: object) -> str:
        """Where Entra sends the browser back after the person logged in: the callback of the server with a code."""
        address = urlsplit(authorization_url)
        asked = {name: values[0] for name, values in parse_qs(address.query).items()}
        assert f"{address.scheme}://{address.netloc}{address.path}" == AUTHORIZATION_URL, authorization_url
        assert (asked["client_id"], asked["code_challenge_method"]) == (self.client_id, "S256"), asked
        assert asked["scope"].split() == [SCOPE, "offline_access"], asked
        self.logins.append(person.name)
        code = secrets.token_urlsafe(16)
        self._tokens_by_code[code] = self.identity_provider.token_for(person, **claims)
        return f"{asked['redirect_uri']}?{urlencode({'code': code, 'state': asked['state']})}"

    def __call__(self, client_id: str, **_settings: object) -> EntraTokenEndpoint:
        """The client of the token endpoint the server opens for each exchange, in place of its HTTP client."""
        assert client_id == self.client_id, client_id
        return EntraTokenEndpoint(self._tokens_by_code)


@dataclass
class EntraTokenEndpoint:
    tokens_by_code: dict[str, str]

    async def fetch_token(
        self, url: str, *, grant_type: str = "authorization_code", **parameters: str
    ) -> dict[str, object]:
        assert (url, grant_type) == (TOKEN_URL, "authorization_code"), (url, grant_type)
        assert "code_verifier" in parameters, parameters
        access_token = self.tokens_by_code.pop(parameters["code"])
        return {
            "access_token": access_token,
            "token_type": "Bearer",
            "scope": SCOPE,
            "expires_in": LIFETIME_SECONDS,
            "expires_at": int(time.time()) + LIFETIME_SECONDS,
        }

    async def aclose(self) -> None:
        return None


@dataclass
class ClientDocuments:
    """The metadata documents the clients publish at their own HTTPS address."""

    documents: dict[str, Mapping[str, object]] = field(default_factory=dict)

    def publish(self, client_id: str, redirect_uri: str) -> None:
        self.documents[client_id] = {
            "client_id": client_id,
            "client_name": "Client con documento",
            "redirect_uris": [redirect_uri],
            "token_endpoint_auth_method": "none",
        }

    async def __call__(self, url: str, **_limits: object) -> SSRFFetchResponse:
        document = self.documents[url]
        return SSRFFetchResponse(json.dumps(document).encode(), 200, {"content-type": "application/json"})
