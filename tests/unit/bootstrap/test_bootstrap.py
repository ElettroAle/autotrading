import base64
import io
import json
from collections.abc import Callable
from dataclasses import fields
from functools import partial
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from autotrading import bootstrap
from autotrading.adapters.configuration.errors import MissingConfigurationError
from autotrading.adapters.configuration.source import ConfigurationSource
from autotrading.adapters.inbound.api.tenant_use_cases import TenantPorts, TenantUseCases
from autotrading.adapters.outbound.forecaster.composition import forecaster_adapters
from autotrading.adapters.outbound.hyperliquid.composition import hyperliquid_adapters
from autotrading.adapters.outbound.libsodium.composition import SealersOfTenant
from autotrading.adapters.outbound.libsodium.mail_password_opener import SodiumMailPasswordOpenerAdapter
from autotrading.adapters.outbound.libsodium.mail_password_sealer import SodiumMailPasswordSealerAdapter
from autotrading.adapters.outbound.libsodium.opener import (
    InvalidPrivateCredentialsKeyError,
    SodiumCredentialOpenerAdapter,
)
from autotrading.adapters.outbound.libsodium.provider_key_sealer import SodiumProviderKeySealerAdapter
from autotrading.adapters.outbound.libsodium.sealer import InvalidCredentialsKeyError, SodiumCredentialSealerAdapter
from autotrading.adapters.outbound.libsodium.source_secrets_sealer import SodiumSourceSecretsSealerAdapter
from autotrading.adapters.outbound.openrouter.composition import openrouter_adapters
from autotrading.adapters.outbound.process_memory.account_activity import ProcessMemoryAccountActivityAdapter
from autotrading.adapters.outbound.process_memory.composition import process_memory_adapters
from autotrading.adapters.outbound.process_memory.market_data import ProcessMemoryMarketDataAdapter
from autotrading.adapters.outbound.worker.account_activity import WorkerAccountActivityAdapter
from autotrading.adapters.outbound.worker.composition import worker_adapters
from autotrading.application.accounts.errors import ExchangeUnavailableError
from autotrading.application.accounts.read_account_state import ReadAccountStateCommand
from autotrading.application.flows.close_flow_positions import ClosingPorts
from autotrading.application.flows.errors import CycleWorkerUnavailableError
from autotrading.application.flows.ports import (
    ClosedPositionRepositoryPort,
    ExitPlanRepositoryPort,
    FlowOpeningsPort,
    FlowPositionsPort,
    FlowRepositoryPort,
    FlowWaitingOrdersCancellationPort,
    PositionClosedNoticePort,
    RunningCyclePort,
)
from autotrading.application.flows.record_manual_closing import QuotaClosings, RecordManualClosingUseCase
from autotrading.application.flows.request_on_demand_cycle import RequestOnDemandCycleCommand
from autotrading.application.notifications.notify_position_closed import NotifyPositionClosedUseCase
from autotrading.application.orders.close_position import ClosePositionCommand
from autotrading.application.orders.errors import OrderAccountNotFoundError, OrderExchangeUnavailableError
from autotrading.application.orders.open_trading_access import OpenTradingAccessCommand, OpenTradingAccessUseCase
from autotrading.application.sources.list_sources import ListSourcesUseCase
from autotrading.application.verification.errors import VerificationAccountNotFoundError
from autotrading.application.verification.run_verification import RunVerificationCommand
from autotrading.bootstrap import (
    create_application,
    create_mcp_application,
    create_worker_application,
    mcp_use_cases,
    source_systems,
    tenant_use_cases,
    worker_source_systems,
    worker_use_cases,
)
from autotrading.domain.accounts.errors import UndeclaredEnvironmentError, UnsupportedEnvironmentError
from autotrading.domain.errors import AutotradingError
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.orders.slippage import Slippage
from autotrading.domain.orders.trading_access import TradingAccess
from autotrading.domain.tenancy.tenant_id import TenantId
from autotrading.domain.tenancy.user_id import UserId
from tests.fakes.account_repository import AccountStore, InMemoryAccountRepositoryAdapter
from tests.fakes.credential_opener import FakeCredentialOpenerAdapter
from tests.fakes.flow_repository import FlowStore, InMemoryFlowRepositoryAdapter
from tests.fakes.mailer import FakeMailerAdapter
from tests.fakes.model_catalog import InMemoryModelCatalogAdapter
from tests.fakes.notification_link import FakeNotificationLinkAdapter
from tests.fakes.outbox import InMemoryOutboxAdapter
from tests.support.accounts import an_account
from tests.support.flows import a_flow
from tests.support.installation import (
    SIMULATION,
    WORKER_TOKEN,
    api_installation_on_testnet,
    dev_installation_on_testnet,
    installation_configuration,
    worker_configuration,
    worker_cycles_of_installation,
)
from tests.support.model_catalog import PLATFORM_MODELS
from tests.support.problems import reason_of
from tests.support.worker import Worker

AUTHENTICATION = {
    "AUTH_ISSUER": "https://login.example.test/tenant/v2.0",
    "AUTH_AUDIENCE": "api://autotrading",
    "AUTH_CLIENT_ID": "swagger-client",
    "AUTH_SCOPE": "api://autotrading/access",
}
ACTIVITY_BODY = {
    "currency": "USDC",
    "balance": "1000",
    "available_margin": "800",
    "positions": [],
    "read_at": "2026-11-20T10:00:00+00:00",
    "marks": {},
}


def providers_of() -> tuple[dict[str, InMemoryModelCatalogAdapter], dict[str, InMemoryModelCatalogAdapter]]:
    """The models of the API: the catalog of the test models, for the agent and for the flows."""
    catalog = InMemoryModelCatalogAdapter(PLATFORM_MODELS)
    return {"models": catalog}, {"models": catalog}


def _sealers(public_key: bytes) -> SealersOfTenant:
    return (
        partial(SodiumCredentialSealerAdapter, public_key, 1),
        partial(SodiumProviderKeySealerAdapter, public_key, 1),
        partial(SodiumMailPasswordSealerAdapter, public_key, 1),
        partial(SodiumSourceSecretsSealerAdapter, public_key, 1),
    )


def test_application_exposes_configured_version_and_environment(tmp_path: Path) -> None:
    application = create_application(installation_configuration(tmp_path, APP_VERSION="1.2.1", APP_ENVIRONMENT="prod"))

    response = TestClient(application).get("/health")

    assert response.json() == {"version": "1.2.1", "environment": "prod"}


def test_application_refuses_to_start_without_version(tmp_path: Path) -> None:
    with pytest.raises(MissingConfigurationError) as raised:
        create_application(installation_configuration(tmp_path, APP_VERSION="  "))

    assert raised.value.name == "APP_VERSION"
    assert str(raised.value) == "configurazione mancante: APP_VERSION"


@pytest.mark.parametrize("environment", [None, " "], ids=["absent", "blank"])
def test_application_refuses_to_start_without_environment(tmp_path: Path, environment: str | None) -> None:
    configuration = installation_configuration(tmp_path)
    if environment is None:
        del configuration["APP_ENVIRONMENT"]
    else:
        configuration["APP_ENVIRONMENT"] = environment

    with pytest.raises(UndeclaredEnvironmentError) as raised:
        create_application(configuration)

    assert str(raised.value) == "ambiente non dichiarato"


@pytest.mark.parametrize("environment", ["staging", "Dev", "production"])
def test_application_refuses_to_start_with_an_unsupported_environment(tmp_path: Path, environment: str) -> None:
    with pytest.raises(UnsupportedEnvironmentError) as raised:
        create_application(installation_configuration(tmp_path, APP_ENVIRONMENT=environment))

    assert raised.value.environment == environment
    assert str(raised.value) == "ambiente non ammesso: sono ammessi dev e prod"


def test_environment_is_accepted_with_surrounding_spaces(tmp_path: Path) -> None:
    application = create_application(installation_configuration(tmp_path, APP_ENVIRONMENT=" dev\n"))

    assert TestClient(application).get("/health").json()["environment"] == "dev"


@pytest.mark.parametrize("name", ["DATABASE_HOST", "DATABASE_NAME", "DATABASE_USER", "DATABASE_PASSWORD_FILE"])
def test_application_refuses_to_start_without_the_database(tmp_path: Path, name: str) -> None:
    with pytest.raises(MissingConfigurationError) as raised:
        create_application(installation_configuration(tmp_path, **{name: ""}))

    assert raised.value.name == name


def test_application_refuses_to_start_with_an_empty_database_secret(tmp_path: Path) -> None:
    configuration = installation_configuration(tmp_path)
    Path(configuration["DATABASE_PASSWORD_FILE"]).write_text("\n", encoding="utf-8")

    with pytest.raises(MissingConfigurationError) as raised:
        create_application(configuration)

    assert raised.value.name == "DATABASE_PASSWORD_FILE"


def test_without_an_issuer_every_protected_function_is_refused_as_not_configured(tmp_path: Path) -> None:
    client = TestClient(create_application(installation_configuration(tmp_path)))

    response = client.get("/me", headers={"Authorization": "Bearer any-token"})

    assert (response.status_code, reason_of(response)) == (503, {"detail": "autenticazione non configurata"})


def test_with_an_issuer_the_openapi_page_logs_in_with_it(tmp_path: Path) -> None:
    client = TestClient(create_application(installation_configuration(tmp_path, **AUTHENTICATION)))

    page = client.get("/docs").text

    assert '"usePkceWithAuthorizationCodeGrant": true' in page
    assert '"clientId": "swagger-client"' in page


@pytest.mark.parametrize("name", ["AUTH_AUDIENCE", "AUTH_CLIENT_ID", "AUTH_SCOPE"])
def test_an_issuer_without_the_rest_of_the_login_refuses_to_start(tmp_path: Path, name: str) -> None:
    with pytest.raises(MissingConfigurationError) as raised:
        create_application(installation_configuration(tmp_path, **{**AUTHENTICATION, name: " "}))

    assert raised.value.name == name


MCP_SERVER = {
    **AUTHENTICATION,
    "MCP_PUBLIC_URL": "https://autotrading.example.ts.net/mcp",
    "MCP_CLIENT_ID": "autotrading-mcp",
}
DIRECTORY_DOCUMENT = {
    "authorization_endpoint": "https://login.example.test/tenant/oauth2/v2.0/authorize",
    "token_endpoint": "https://login.example.test/tenant/oauth2/v2.0/token",
}


def mcp_server_configuration(tmp_path: Path, **overrides: str) -> dict[str, str]:
    """The configuration of the MCP server, with the key and the directory of the state of its authorization server
    (ADR stato-del-proxy-oauth-cifrato-su-un-volume)."""
    key = tmp_path / "mcp_authorization_key"
    key.write_text("k" * 48, encoding="utf-8")
    state = tmp_path / "mcp-authorization"
    state.mkdir(exist_ok=True)
    authorization = {"MCP_AUTHORIZATION_KEY_FILE": str(key), "MCP_AUTHORIZATION_DIRECTORY": str(state)}
    return installation_configuration(tmp_path, **{**MCP_SERVER, **authorization, **overrides})


def test_the_mcp_server_starts_with_the_configuration_of_the_api_and_its_authorization_server(tmp_path: Path) -> None:
    """The server reads the login endpoints of the directory when it starts, for its authorization server (ADR
    server-di-autorizzazione-mcp-con-il-proxy-oauth-di-fastmcp)."""
    with patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps(DIRECTORY_DOCUMENT).encode())):
        client = TestClient(create_mcp_application(mcp_server_configuration(tmp_path, APP_VERSION="1.2.1")))

    assert client.get("/health").json() == {"name": "AutoTrading", "version": "1.2.1"}
    metadata = client.get("/.well-known/oauth-authorization-server").json()
    assert metadata["authorization_endpoint"] == "https://autotrading.example.ts.net/mcp/authorize"


@pytest.mark.parametrize(
    "name",
    ["AUTH_ISSUER", "MCP_PUBLIC_URL", "MCP_CLIENT_ID", "MCP_AUTHORIZATION_DIRECTORY", "MCP_AUTHORIZATION_KEY_FILE"],
)
def test_the_mcp_server_refuses_to_start_without_the_directory_or_its_address(tmp_path: Path, name: str) -> None:
    with pytest.raises(MissingConfigurationError) as raised:
        create_mcp_application(mcp_server_configuration(tmp_path, **{name: " "}))

    assert raised.value.name == name


def test_the_tools_of_the_mcp_server_call_the_use_cases_of_the_api_for_the_tenant(tmp_path: Path) -> None:
    configuration = installation_configuration(tmp_path)
    public_key = base64.b64decode(Path(configuration["CREDENTIALS_PUBLIC_KEY_FILE"]).read_text(encoding="utf-8"))
    worker = worker_adapters(ConfigurationSource(configuration))
    factory = tenant_use_cases(
        create_engine("sqlite://"),
        _sealers(public_key),
        api_installation_on_testnet(),
        (worker, process_memory_adapters()),
        providers_of(),
    )
    tenant_id = TenantId.new()
    api = factory(tenant_id)

    mcp = mcp_use_cases(lambda asked: api if asked == tenant_id else factory(asked))(tenant_id)

    names = [field.name for field in fields(mcp)]
    assert [getattr(mcp, name) for name in names] == [getattr(api, name) for name in names]


def test_application_refuses_to_start_without_the_credentials_key(tmp_path: Path) -> None:
    with pytest.raises(MissingConfigurationError) as raised:
        create_application(installation_configuration(tmp_path, CREDENTIALS_PUBLIC_KEY_FILE=""))

    assert raised.value.name == "CREDENTIALS_PUBLIC_KEY_FILE"


@pytest.mark.parametrize("content", ["not base64 at all!", "c2hvcnQ="], ids=["not-base64", "short-key"])
def test_application_refuses_to_start_with_a_malformed_credentials_key(tmp_path: Path, content: str) -> None:
    configuration = installation_configuration(tmp_path)
    Path(configuration["CREDENTIALS_PUBLIC_KEY_FILE"]).write_text(content, encoding="utf-8")

    with pytest.raises(InvalidCredentialsKeyError):
        create_application(configuration)


def test_each_tenant_gets_use_cases_bound_to_it(tmp_path: Path) -> None:
    configuration = installation_configuration(tmp_path)
    public_key = base64.b64decode(Path(configuration["CREDENTIALS_PUBLIC_KEY_FILE"]).read_text(encoding="utf-8"))
    worker = worker_adapters(ConfigurationSource(configuration))
    factory = tenant_use_cases(
        create_engine("sqlite://"),
        _sealers(public_key),
        api_installation_on_testnet(),
        (worker, process_memory_adapters()),
        providers_of(),
    )

    first, second = factory(TenantId.new()), factory(TenantId.new())

    assert first.register_account is not second.register_account
    assert first.read_account_state is not second.read_account_state


def test_the_worker_is_asked_for_the_tenant_of_the_request(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store, tenant_id = AccountStore(), TenantId.new()
    account = an_account(tenant_id)
    store.accounts.append(account)
    monkeypatch.setattr(
        bootstrap,
        "SqlAlchemyAccountRepositoryAdapter",
        lambda _, tenant: InMemoryAccountRepositoryAdapter(store, tenant),
    )
    asked: list[httpx.Request] = []

    def worker_answer(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return httpx.Response(503, json={"detail": "exchange non raggiungibile"})

    configuration = installation_configuration(tmp_path)
    public_key = base64.b64decode(Path(configuration["CREDENTIALS_PUBLIC_KEY_FILE"]).read_text(encoding="utf-8"))
    worker = worker_adapters(ConfigurationSource(configuration), httpx.MockTransport(worker_answer))
    factory = tenant_use_cases(
        create_engine("sqlite://"),
        _sealers(public_key),
        api_installation_on_testnet(),
        (worker, process_memory_adapters()),
        providers_of(),
    )

    with pytest.raises(ExchangeUnavailableError):
        factory(tenant_id).read_account_state.execute(ReadAccountStateCommand(account.id))

    assert [request.url.path for request in asked] == [f"/tenants/{tenant_id.value}/accounts/{account.id.value}/state"]
    assert asked[0].headers["Authorization"] == f"Bearer {WORKER_TOKEN}"


def _ports_of_the_api(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, worker_answer: Callable[[httpx.Request], httpx.Response]
) -> Callable[[TenantId], TenantPorts]:
    """The ports the API composes for each request, with the worker answering as the test says."""
    composed: list[TenantPorts] = []
    real_on = TenantUseCases.on

    def on(tenant_id: TenantId, ports: TenantPorts) -> TenantUseCases:
        composed.append(ports)
        return real_on(tenant_id, ports)

    monkeypatch.setattr(TenantUseCases, "on", staticmethod(on))
    configuration = installation_configuration(tmp_path)
    public_key = base64.b64decode(Path(configuration["CREDENTIALS_PUBLIC_KEY_FILE"]).read_text(encoding="utf-8"))
    worker = worker_adapters(ConfigurationSource(configuration), httpx.MockTransport(worker_answer))
    factory = tenant_use_cases(
        create_engine("sqlite://"),
        _sealers(public_key),
        api_installation_on_testnet(),
        (worker, process_memory_adapters()),
        providers_of(),
    )

    def ports_of(tenant_id: TenantId) -> TenantPorts:
        factory(tenant_id)
        return composed[-1]

    return ports_of


def test_the_api_reads_the_account_through_the_memory_of_the_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ports = _ports_of_the_api(tmp_path, monkeypatch, lambda _: httpx.Response(503))(TenantId.new())

    assert isinstance(ports.account_activity, ProcessMemoryAccountActivityAdapter)
    assert ports.flow_checks.accounts.activity is ports.account_activity
    assert isinstance(ports.account_transfers, WorkerAccountActivityAdapter)


def test_two_requests_of_a_tenant_read_an_account_from_the_worker_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[str] = []

    def worker_answer(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.path)
        return httpx.Response(200, json=ACTIVITY_BODY)

    ports_of, tenant_id, account_id = _ports_of_the_api(tmp_path, monkeypatch, worker_answer), TenantId.new(), uuid4()

    first = ports_of(tenant_id).account_activity.execute(account_id)
    second = ports_of(tenant_id).account_activity.execute(account_id)

    assert asked == [f"/tenants/{tenant_id.value}/accounts/{account_id}/activity"]
    assert second == first


@pytest.mark.parametrize("name", ["WORKER_URL", "WORKER_TOKEN_FILE"])
def test_application_refuses_to_start_without_the_worker(tmp_path: Path, name: str) -> None:
    with pytest.raises(MissingConfigurationError) as raised:
        create_application(installation_configuration(tmp_path, **{name: ""}))

    assert raised.value.name == name


def test_application_refuses_to_start_without_the_forecaster_its_sources_declare(tmp_path: Path) -> None:
    with pytest.raises(AutotradingError):
        create_application(installation_configuration(tmp_path, FORECASTER_URL=""))


def test_the_sources_of_the_worker_remember_the_current_values_of_the_market_and_those_of_the_api_do_not() -> None:
    forecaster = forecaster_adapters(ConfigurationSource({"FORECASTER_URL": "http://forecaster:8000"}))
    hyperliquid = hyperliquid_adapters()

    of_the_api, of_the_worker = source_systems(hyperliquid, forecaster), worker_source_systems(hyperliquid, forecaster)

    assert isinstance(of_the_worker.market, ProcessMemoryMarketDataAdapter)
    assert of_the_api.market is hyperliquid[-2]
    assert of_the_worker.market.indicators_declaration() == of_the_api.market.indicators_declaration()


def test_the_sources_of_the_api_are_offered_by_the_adapters_of_the_installation() -> None:
    forecaster = forecaster_adapters(ConfigurationSource({"FORECASTER_URL": "http://forecaster:8000"}))

    catalog = ListSourcesUseCase(source_systems(hyperliquid_adapters(), forecaster)).execute()

    assert [(source.name, [adapter.name for adapter in source.adapters]) for source in catalog.sources] == [
        ("indicatori", ["Hyperliquid"]),
        ("pivot", ["Hyperliquid"]),
        ("forecast", ["Prophet"]),
        ("sentiment", ["alternative.me", "CoinMarketCap"]),
        ("notizie", ["RSS"]),
        ("whale", ["Arkham"]),
        ("volumi", ["Binance"]),
        ("social", ["LunarCrush"]),
    ]


def test_the_worker_answers_only_with_the_token_generated_on_the_machine(tmp_path: Path) -> None:
    client = TestClient(create_worker_application(worker_configuration(tmp_path)))
    path = f"/tenants/{uuid4()}/accounts/{uuid4()}/state"

    response = client.get(path, headers={"Authorization": "Bearer another-token"})

    assert (response.status_code, reason_of(response)) == (401, {"detail": "non autenticato"})
    assert client.get("/health").json() == {"status": "ok"}


def test_the_worker_gives_the_api_the_catalog_of_its_litellm_library(tmp_path: Path) -> None:
    client = TestClient(create_worker_application(worker_configuration(tmp_path)))

    response = client.get("/internal/model-catalog", headers={"Authorization": f"Bearer {WORKER_TOKEN}"})

    assert response.status_code == 200
    providers = {model["name"].partition("/")[0] for model in response.json()["models"]}
    assert providers == {"anthropic", "deepseek", "openai"}


def test_the_worker_publishes_no_documentation(tmp_path: Path) -> None:
    client = TestClient(create_worker_application(worker_configuration(tmp_path)))

    assert (client.get("/openapi.json").status_code, client.get("/docs").status_code) == (404, 404)


@pytest.mark.parametrize(
    "name",
    [
        "APP_ENVIRONMENT",
        "CREDENTIALS_PRIVATE_KEY_FILE",
        "WORKER_TOKEN_FILE",
        "DATABASE_PASSWORD_FILE",
        "FORECASTER_URL",
    ],
)
def test_the_worker_refuses_to_start_without_its_configuration(tmp_path: Path, name: str) -> None:
    with pytest.raises(AutotradingError):
        create_worker_application(worker_configuration(tmp_path, **{name: ""}))


@pytest.mark.parametrize("content", ["not base64 at all!", "c2hvcnQ="], ids=["not-base64", "short-key"])
def test_the_worker_refuses_to_start_with_a_malformed_private_key(tmp_path: Path, content: str) -> None:
    configuration = worker_configuration(tmp_path)
    Path(configuration["CREDENTIALS_PRIVATE_KEY_FILE"]).write_text(content, encoding="utf-8")

    with pytest.raises(InvalidPrivateCredentialsKeyError):
        create_worker_application(configuration)


def test_the_worker_refuses_to_start_with_an_invalid_slippage(tmp_path: Path) -> None:
    with pytest.raises(AutotradingError):
        create_worker_application(worker_configuration(tmp_path, ORDER_MAX_SLIPPAGE_PERCENT="five"))


def test_the_access_to_trade_is_opened_from_the_account_of_the_tenant() -> None:
    worker = Worker()
    account = worker.saved_account()
    credentials = worker.vault[account.credentials.ciphertext][2]
    accesses = OpenTradingAccessUseCase(
        InMemoryAccountRepositoryAdapter(worker.store, account.tenant_id), FakeCredentialOpenerAdapter(worker.vault)
    )

    assert accesses.execute(OpenTradingAccessCommand(account.id.value)) == TradingAccess(
        "Hyperliquid", credentials.values
    )


def test_an_account_of_another_tenant_gives_no_access_to_trade() -> None:
    worker = Worker()
    theirs = worker.saved_account(TenantId.new())
    opener = FakeCredentialOpenerAdapter(worker.vault)
    accesses = OpenTradingAccessUseCase(InMemoryAccountRepositoryAdapter(worker.store, TenantId.new()), opener)

    with pytest.raises(OrderAccountNotFoundError):
        accesses.execute(OpenTradingAccessCommand(theirs.id.value))

    assert opener.opened_accesses == []


def test_each_tenant_gets_worker_use_cases_bound_to_it() -> None:
    opener = SodiumCredentialOpenerAdapter({})
    environment, hyperliquid, _, _ = dev_installation_on_testnet()
    factory = worker_use_cases(
        create_engine("sqlite://"),
        (opener, partial(SodiumMailPasswordOpenerAdapter, {})),
        (environment, Slippage.default(), hyperliquid, SIMULATION),
        (InMemoryOutboxAdapter(), FakeMailerAdapter(), FakeNotificationLinkAdapter()),
        worker_cycles_of_installation(opener),
    )

    first, second = factory(TenantId.new()), factory(TenantId.new())

    assert first.close_exchange_position is not second.close_exchange_position
    assert first.read_exchange_state is not second.read_exchange_state
    assert first.run_exchange_verification is not second.run_exchange_verification
    assert first.run_cycle_on_demand is not second.run_cycle_on_demand


def test_the_cycle_asked_for_now_is_asked_to_the_worker_for_the_tenant(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    flows, tenant_id = FlowStore(), TenantId.new()
    flow = a_flow(tenant_id, status=FlowStatus.ACTIVE)
    flows.flows.append(flow)
    monkeypatch.setattr(
        bootstrap, "SqlAlchemyFlowRepositoryAdapter", lambda _, tenant: InMemoryFlowRepositoryAdapter(flows, tenant)
    )
    asked: list[httpx.Request] = []

    def worker_answer(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return httpx.Response(500, json={"detail": "errore interno"})

    configuration = installation_configuration(tmp_path)
    public_key = base64.b64decode(Path(configuration["CREDENTIALS_PUBLIC_KEY_FILE"]).read_text(encoding="utf-8"))
    worker = worker_adapters(ConfigurationSource(configuration), httpx.MockTransport(worker_answer))
    factory = tenant_use_cases(
        create_engine("sqlite://"),
        _sealers(public_key),
        api_installation_on_testnet(),
        (worker, process_memory_adapters()),
        providers_of(),
    )

    with pytest.raises(CycleWorkerUnavailableError):
        factory(tenant_id).request_on_demand_cycle.execute(RequestOnDemandCycleCommand(flow.id.value))

    assert [request.url.path for request in asked] == [f"/tenants/{tenant_id.value}/flows/{flow.id.value}/cycles"]
    assert asked[0].headers["Authorization"] == f"Bearer {WORKER_TOKEN}"


def test_the_close_is_asked_to_the_worker_for_the_tenant_and_the_user(tmp_path: Path) -> None:
    asked: list[httpx.Request] = []

    def worker_answer(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        # The orders at limit waiting on the asset are ended first (ADR
        # ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti): the worker has none, then cannot close.
        if request.url.path.endswith("/waiting-orders/end"):
            return httpx.Response(204)
        return httpx.Response(503, json={"detail": "exchange non raggiungibile"})

    configuration = installation_configuration(tmp_path)
    public_key = base64.b64decode(Path(configuration["CREDENTIALS_PUBLIC_KEY_FILE"]).read_text(encoding="utf-8"))
    worker = worker_adapters(ConfigurationSource(configuration), httpx.MockTransport(worker_answer))
    factory = tenant_use_cases(
        create_engine("sqlite://"),
        _sealers(public_key),
        api_installation_on_testnet(),
        (worker, process_memory_adapters()),
        providers_of(),
    )
    tenant_id, account_id = TenantId.new(), uuid4()

    with pytest.raises(OrderExchangeUnavailableError):
        factory(tenant_id).close_position.execute(ClosePositionCommand(account_id, "BTC", UserId("oid-anna")))

    assert [request.url.path for request in asked] == [
        f"/tenants/{tenant_id.value}/waiting-orders/end",
        f"/tenants/{tenant_id.value}/accounts/{account_id}/positions/BTC/close",
    ]
    assert asked[0].headers["Authorization"] == f"Bearer {WORKER_TOKEN}"


def test_the_procedure_is_asked_to_the_worker_for_the_tenant_and_the_user(tmp_path: Path) -> None:
    asked: list[httpx.Request] = []

    def worker_answer(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return httpx.Response(404, json={"detail": "non trovato"})

    configuration = installation_configuration(tmp_path)
    public_key = base64.b64decode(Path(configuration["CREDENTIALS_PUBLIC_KEY_FILE"]).read_text(encoding="utf-8"))
    worker = worker_adapters(ConfigurationSource(configuration), httpx.MockTransport(worker_answer))
    factory = tenant_use_cases(
        create_engine("sqlite://"),
        _sealers(public_key),
        api_installation_on_testnet(),
        (worker, process_memory_adapters()),
        providers_of(),
    )
    tenant_id, account_id = TenantId.new(), uuid4()

    with pytest.raises(VerificationAccountNotFoundError):
        factory(tenant_id).run_verification.execute(RunVerificationCommand(account_id, UserId("oid-anna")))

    assert [request.url.path for request in asked] == [
        f"/tenants/{tenant_id.value}/accounts/{account_id}/verifications"
    ]


def test_the_api_notifies_stops_and_manual_closings_with_the_same_notice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    notices: list[PositionClosedNoticePort] = []
    real_stop_ports, real_manual_closing = ClosingPorts, RecordManualClosingUseCase

    def closing_ports(
        *ports: *tuple[
            RunningCyclePort,
            FlowPositionsPort,
            FlowOpeningsPort,
            ClosedPositionRepositoryPort,
            PositionClosedNoticePort,
            ExitPlanRepositoryPort,
            FlowWaitingOrdersCancellationPort,
        ],
    ) -> ClosingPorts:
        notices.append(ports[4])
        return real_stop_ports(*ports)

    def manual_closing(
        *ports: *tuple[
            FlowRepositoryPort,
            FlowOpeningsPort,
            ClosedPositionRepositoryPort,
            PositionClosedNoticePort,
            ExitPlanRepositoryPort,
            QuotaClosings,
        ],
    ) -> RecordManualClosingUseCase:
        notices.append(ports[3])
        return real_manual_closing(*ports)

    monkeypatch.setattr(bootstrap, "ClosingPorts", closing_ports)
    monkeypatch.setattr(bootstrap, "RecordManualClosingUseCase", manual_closing)
    configuration = installation_configuration(tmp_path)
    public_key = base64.b64decode(Path(configuration["CREDENTIALS_PUBLIC_KEY_FILE"]).read_text(encoding="utf-8"))
    worker = worker_adapters(ConfigurationSource(configuration))
    factory = tenant_use_cases(
        create_engine("sqlite://"),
        _sealers(public_key),
        api_installation_on_testnet(),
        (worker, process_memory_adapters()),
        providers_of(),
    )

    factory(TenantId.new())

    assert len(notices) == 2
    assert all(isinstance(notice, NotifyPositionClosedUseCase) for notice in notices)
    assert notices[0] is notices[1]


def test_the_catalogs_of_the_gateways_are_listed_by_their_names() -> None:
    gateways = openrouter_adapters()

    assert bootstrap.model_catalogs_of(gateways) == {
        name: gateway.model_catalog() for name, gateway in gateways.items()
    }
