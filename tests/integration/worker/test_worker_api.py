"""The internal API of the worker for real: the application of the worker, served by uvicorn on the PostgreSQL of the
test, answers the adapters of the API over HTTP (ADR 0021, ADR test-di-integrazione-degli-adapter-di-sistemi-esterni).

With the token of the machine each adapter gets the answer of the worker, turned into the result or the error of its
port; with a wrong token the refusal of the worker. Each call reads, or asks about an account or a flow the tenant does
not have: no order and no message leaves the worker.
"""

import socket
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from uuid import uuid4

import pytest
import uvicorn
from sqlalchemy import Engine

from autotrading.adapters.configuration.source import ConfigurationSource
from autotrading.adapters.outbound.sqlalchemy.database import APPLICATION_ROLE
from autotrading.adapters.outbound.worker.composition import (
    WorkerAdaptersOfTenant,
    worker_adapters,
    worker_model_catalog_adapters,
)
from autotrading.application.accounts.errors import AccountNotFoundError, WorkerUnavailableError
from autotrading.application.agent.errors import ModelCatalogUnavailableError
from autotrading.application.flows.errors import (
    CycleWorkerUnavailableError,
    FlowAccountNotFoundError,
    FlowExchangeUnavailableError,
    FlowNotFoundError,
)
from autotrading.application.notifications.errors import EmailNotDeliveredError, MailServerNotConfiguredError
from autotrading.application.orders.errors import OrderAccountNotFoundError, OrderWorkerUnavailableError
from autotrading.application.verification.errors import (
    VerificationAccountNotFoundError,
    VerificationWorkerUnavailableError,
)
from autotrading.bootstrap import create_worker_application
from autotrading.domain.accounts.account_id import AccountId
from autotrading.domain.flows.statistics_period import TimeWindow
from autotrading.domain.tenancy.tenant_id import TenantId
from autotrading.domain.tenancy.user_id import UserId
from tests.support.installation import installation_configuration, worker_configuration
from tests.support.postgres import TEST_PASSWORD, migrated_database

pytestmark = pytest.mark.integration

STARTUP_SECONDS = 30.0
WRONG_TOKEN = "not-the-token-of-the-machine"  # noqa: S105 - refused by the worker
ANNA = UserId("anna")

type Call = Callable[[WorkerAdaptersOfTenant], None]


def _state(adapters: WorkerAdaptersOfTenant) -> None:
    adapters[1].read_state(AccountId.new())


def _activity(adapters: WorkerAdaptersOfTenant) -> None:
    adapters[2].execute(uuid4())


def _transfers(adapters: WorkerAdaptersOfTenant) -> None:
    adapters[2].transfers(uuid4(), TimeWindow(None, None))


def _closing(adapters: WorkerAdaptersOfTenant) -> None:
    adapters[3].close(uuid4(), "BTC", ANNA, None)


def _verification(adapters: WorkerAdaptersOfTenant) -> None:
    adapters[4].run(uuid4(), ANNA, None)


def _ledger(adapters: WorkerAdaptersOfTenant) -> None:
    adapters[6].record(uuid4())


def _cycle(adapters: WorkerAdaptersOfTenant) -> None:
    adapters[7].run(uuid4())


def _test_email(adapters: WorkerAdaptersOfTenant) -> None:
    adapters[8].send_test()


def _waiting_orders(adapters: WorkerAdaptersOfTenant) -> None:
    adapters[10].execute(uuid4())


# What the worker answers each adapter about an account or a flow the tenant does not have, and with a wrong token.
REFUSALS: list[tuple[Call, type[Exception], type[Exception]]] = [
    (_state, AccountNotFoundError, WorkerUnavailableError),
    (_activity, FlowAccountNotFoundError, FlowExchangeUnavailableError),
    (_transfers, FlowAccountNotFoundError, FlowExchangeUnavailableError),
    (_closing, OrderAccountNotFoundError, OrderWorkerUnavailableError),
    (_verification, VerificationAccountNotFoundError, VerificationWorkerUnavailableError),
    (_ledger, FlowAccountNotFoundError, FlowExchangeUnavailableError),
    (_cycle, FlowNotFoundError, CycleWorkerUnavailableError),
    (_test_email, MailServerNotConfiguredError, EmailNotDeliveredError),
]


@pytest.fixture(scope="module")
def database(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Engine]:
    with migrated_database(Path(tmp_path_factory.mktemp("database"))) as engine:
        yield engine


@pytest.fixture(scope="module")
def worker_url(database: Engine, tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    """The worker of an installation on the database of the test, served by uvicorn on a free local port."""
    secrets = Path(tmp_path_factory.mktemp("worker"))
    password = secrets / "database_password"
    password.write_text(TEST_PASSWORD, encoding="utf-8")
    configuration = worker_configuration(
        secrets,
        DATABASE_HOST=str(database.url.host),
        DATABASE_PORT=str(database.url.port),
        DATABASE_NAME=str(database.url.database),
        DATABASE_USER=APPLICATION_ROLE,
        DATABASE_PASSWORD_FILE=str(password),
    )
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    server = uvicorn.Server(uvicorn.Config(create_worker_application(configuration), log_level="warning"))
    serving = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    serving.start()
    _wait_until_started(server)
    yield f"http://127.0.0.1:{listener.getsockname()[1]}"
    server.should_exit = True
    serving.join(STARTUP_SECONDS)
    listener.close()


def _wait_until_started(server: uvicorn.Server) -> None:
    deadline = time.monotonic() + STARTUP_SECONDS
    while not server.started:
        assert time.monotonic() < deadline, "il worker non è partito"
        time.sleep(0.05)


def _api_source(worker_url: str, secrets: Path, token: str | None = None) -> ConfigurationSource:
    """What the API of the same installation receives: the address of the worker and the token of the machine."""
    overrides = {"WORKER_URL": worker_url}
    if token is not None:
        token_file = secrets / "wrong_worker_token"
        token_file.write_text(token, encoding="utf-8")
        overrides["WORKER_TOKEN_FILE"] = str(token_file)
    return ConfigurationSource(installation_configuration(secrets, **overrides))


@pytest.fixture
def adapters(worker_url: str, tmp_path: Path) -> WorkerAdaptersOfTenant:
    return worker_adapters(_api_source(worker_url, tmp_path))(TenantId.new())


@pytest.fixture
def adapters_with_a_wrong_token(worker_url: str, tmp_path: Path) -> WorkerAdaptersOfTenant:
    return worker_adapters(_api_source(worker_url, tmp_path, WRONG_TOKEN))(TenantId.new())


WITH_THE_TOKEN = [pytest.param(call, refusal, id=call.__name__) for call, refusal, _ in REFUSALS]
WITH_A_WRONG_TOKEN = [pytest.param(call, refusal, id=call.__name__) for call, _, refusal in REFUSALS]


@pytest.mark.parametrize(("call", "refusal"), WITH_THE_TOKEN)
def test_with_the_token_the_worker_answers_what_the_tenant_does_not_have(
    adapters: WorkerAdaptersOfTenant, call: Call, refusal: type[Exception]
) -> None:
    with pytest.raises(refusal):
        call(adapters)


@pytest.mark.parametrize(("call", "refusal"), WITH_A_WRONG_TOKEN)
def test_with_a_wrong_token_the_worker_refuses_and_the_adapter_says_it_is_not_available(
    adapters_with_a_wrong_token: WorkerAdaptersOfTenant, call: Call, refusal: type[Exception]
) -> None:
    with pytest.raises(refusal):
        call(adapters_with_a_wrong_token)


def test_with_the_token_the_waiting_orders_of_a_flow_without_any_are_ended_at_once(
    adapters: WorkerAdaptersOfTenant,
) -> None:
    _waiting_orders(adapters)


def test_with_a_wrong_token_the_waiting_orders_are_not_ended(
    adapters_with_a_wrong_token: WorkerAdaptersOfTenant,
) -> None:
    with pytest.raises(FlowExchangeUnavailableError):
        _waiting_orders(adapters_with_a_wrong_token)


def test_with_the_token_the_worker_without_a_bot_gives_no_start_link(
    adapters: WorkerAdaptersOfTenant, caplog: pytest.LogCaptureFixture
) -> None:
    assert adapters[0].start_link("codice-di-prova") is None
    assert "link del bot non letto dal worker" not in caplog.text


def test_with_a_wrong_token_the_start_link_is_not_read(
    adapters_with_a_wrong_token: WorkerAdaptersOfTenant, caplog: pytest.LogCaptureFixture
) -> None:
    assert adapters_with_a_wrong_token[0].start_link("codice-di-prova") is None
    assert [record.__dict__.get("cause") for record in caplog.records] == ["401"]


def test_with_the_token_the_catalog_of_the_models_of_the_worker_is_read(worker_url: str, tmp_path: Path) -> None:
    (catalog,) = worker_model_catalog_adapters(_api_source(worker_url, tmp_path)).values()

    assert catalog.catalog().models


def test_with_a_wrong_token_the_catalog_of_the_models_is_not_available(worker_url: str, tmp_path: Path) -> None:
    (catalog,) = worker_model_catalog_adapters(_api_source(worker_url, tmp_path, WRONG_TOKEN)).values()

    with pytest.raises(ModelCatalogUnavailableError):
        catalog.catalog()
