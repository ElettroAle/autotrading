from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from autotrading.adapters.configuration.errors import InvalidConfigurationError, MissingConfigurationError
from autotrading.adapters.configuration.source import ConfigurationSource
from autotrading.adapters.inbound.mcp.composition import mcp_adapters
from autotrading.adapters.inbound.mcp.server import McpApplication
from autotrading.adapters.inbound.mcp.use_cases import McpUseCases
from autotrading.application.tenancy.ports import LoginEndpoints
from autotrading.application.tenancy.resolve_tenant import ResolveTenantUseCase
from autotrading.domain.tenancy.tenant_id import TenantId
from autotrading.domain.tenancy.verified_identity import VerifiedIdentity
from tests.fakes.tenant_repository import InMemoryTenantRepositoryAdapter

PUBLIC_URL = "https://autotrading.example.ts.net/mcp"
SERVER = {
    "APP_VERSION": "1.2.1",
    "MCP_PUBLIC_URL": PUBLIC_URL,
    "MCP_CLIENT_ID": "autotrading-mcp-test",
    "AUTH_ISSUER": "https://login.example.test/tenant/v2.0",
    "AUTH_SCOPE": "api://autotrading/access",
}
AUTHORIZATION_KEY = "k" * 48
CLIENT_NAME = "Client mai visto"
REDIRECT = "https://client.example.test/callback"


class UnusedVerifier:
    def verify(self, token: str) -> VerifiedIdentity:
        raise AssertionError(token)


class StubLogin:
    def endpoints(self) -> LoginEndpoints:
        return LoginEndpoints("https://login.example.test/authorize", "https://login.example.test/token")


def _no_use_cases(tenant_id: TenantId) -> McpUseCases:
    raise AssertionError(tenant_id)


@pytest.fixture
def configuration(tmp_path: Path) -> dict[str, str]:
    key = tmp_path / "mcp_authorization_key"
    key.write_text(AUTHORIZATION_KEY, encoding="utf-8")
    state = tmp_path / "mcp-authorization"
    state.mkdir()
    return SERVER | {"MCP_AUTHORIZATION_KEY_FILE": str(key), "MCP_AUTHORIZATION_DIRECTORY": str(state)}


def _server(values: dict[str, str], *, login: bool = True) -> McpApplication:
    resolve_tenant = ResolveTenantUseCase(InMemoryTenantRepositoryAdapter())
    adapters = (UnusedVerifier(), StubLogin()) if login else None
    return mcp_adapters(ConfigurationSource(values), resolve_tenant, _no_use_cases, adapters)


def test_the_server_declares_its_version_and_is_the_authorization_server_of_its_resource(
    configuration: dict[str, str],
) -> None:
    client = TestClient(_server(configuration))

    assert client.get("/health").json() == {"name": "AutoTrading", "version": "1.2.1"}
    metadata = client.get("/.well-known/oauth-protected-resource/mcp").json()
    assert (metadata["resource"], metadata["authorization_servers"]) == (PUBLIC_URL, [PUBLIC_URL])


def test_the_login_of_a_client_goes_to_the_directory_with_the_client_of_the_server(
    configuration: dict[str, str],
) -> None:
    client = TestClient(_server(configuration), base_url="https://autotrading.example.ts.net")
    registered = client.post("/mcp/register", json={"redirect_uris": [REDIRECT], "token_endpoint_auth_method": "none"})

    authorize = client.get(
        "/mcp/authorize",
        params={
            "response_type": "code",
            "client_id": registered.json()["client_id"],
            "redirect_uri": REDIRECT,
            "code_challenge": "x" * 43,
            "code_challenge_method": "S256",
            "state": "s",
        },
        follow_redirects=False,
    )

    assert registered.status_code == 201
    assert authorize.headers["location"].startswith(f"{PUBLIC_URL}/consent?txn_id=")


def test_the_state_of_the_authorization_server_is_written_encrypted_in_its_directory(
    configuration: dict[str, str],
) -> None:
    client = TestClient(_server(configuration), base_url="https://autotrading.example.ts.net")

    client.post("/mcp/register", json={"client_name": CLIENT_NAME, "redirect_uris": [REDIRECT]})

    files = [path for path in Path(configuration["MCP_AUTHORIZATION_DIRECTORY"]).rglob("*") if path.is_file()]
    written = "".join(path.read_text(encoding="utf-8") for path in files)
    assert files
    assert [text for text in (CLIENT_NAME, REDIRECT, AUTHORIZATION_KEY) if text in written] == []


def test_without_the_directory_the_server_refuses_to_start(configuration: dict[str, str]) -> None:
    with pytest.raises(MissingConfigurationError) as raised:
        _server(configuration, login=False)

    assert raised.value.name == "AUTH_ISSUER"


@pytest.mark.parametrize(
    "name",
    ["APP_VERSION", "MCP_PUBLIC_URL", "AUTH_SCOPE", "MCP_CLIENT_ID", "MCP_AUTHORIZATION_DIRECTORY"],
)
def test_the_server_refuses_to_start_without_its_configuration(configuration: dict[str, str], name: str) -> None:
    with pytest.raises(MissingConfigurationError) as raised:
        _server(configuration | {name: " "})

    assert raised.value.name == name


def test_the_key_of_the_authorization_comes_only_from_its_file(configuration: dict[str, str]) -> None:
    without_file = {name: value for name, value in configuration.items() if name != "MCP_AUTHORIZATION_KEY_FILE"}

    with pytest.raises(MissingConfigurationError) as raised:
        _server(without_file | {"MCP_AUTHORIZATION_KEY": AUTHORIZATION_KEY})

    assert raised.value.name == "MCP_AUTHORIZATION_KEY_FILE"


def test_a_short_key_of_the_authorization_refuses_to_start(configuration: dict[str, str]) -> None:
    Path(configuration["MCP_AUTHORIZATION_KEY_FILE"]).write_text("short", encoding="utf-8")

    with pytest.raises(InvalidConfigurationError) as raised:
        _server(configuration)

    assert raised.value.name == "MCP_AUTHORIZATION_KEY_FILE"


def test_a_public_address_not_on_https_refuses_to_start(configuration: dict[str, str]) -> None:
    with pytest.raises(InvalidConfigurationError) as raised:
        _server(configuration | {"MCP_PUBLIC_URL": "http://autotrading.example.ts.net/mcp"})

    assert raised.value.name == "MCP_PUBLIC_URL"
