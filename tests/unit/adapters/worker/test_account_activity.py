"""The API side and the worker side of the activity of an account, run against each other in memory (ADR 0044)."""

from decimal import Decimal
from secrets import token_hex
from uuid import uuid4

import httpx
import pytest

from autotrading.adapters.inbound.api.worker import create_worker_api
from autotrading.adapters.outbound.worker.account_activity import TIMEOUT_SECONDS, WorkerAccountActivityAdapter
from autotrading.application.flows.errors import FlowAccountNotFoundError, FlowExchangeUnavailableError
from autotrading.domain.flows.asset_quota import AssetQuota
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.statistics_period import TimeWindow
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.support.activity import a_position, an_activity
from tests.support.platform import HYPERLIQUID
from tests.support.served_in_memory import served_in_memory
from tests.support.worker import TENANT, TOKEN, Worker

REFUSED = "connection refused"


@pytest.fixture
def worker() -> Worker:
    return Worker()


def adapter_on(worker: Worker, token: str = TOKEN, tenant_id: TenantId = TENANT) -> WorkerAccountActivityAdapter:
    return WorkerAccountActivityAdapter(served_in_memory(create_worker_api(TOKEN, worker.for_tenant)), token, tenant_id)


def answering(status: int, body: object) -> WorkerAccountActivityAdapter:
    transport = httpx.MockTransport(lambda _: httpx.Response(status, json=body))
    return WorkerAccountActivityAdapter(httpx.Client(transport=transport, base_url="http://worker"), TOKEN, TENANT)


def test_the_activity_read_by_the_worker_arrives_unchanged(worker: Worker) -> None:
    account = worker.saved_account()
    address = worker.vault[account.credentials.ciphertext][2].value("account_address")
    activity = an_activity(
        balance=Decimal("1012.5"),
        positions=(
            a_position(
                "BTC",
                margin=Decimal(100),
                unrealized_pnl=Decimal("-1.5"),
                leverage=3,
                entry_price=Decimal("60000.5"),
                mark_price=Decimal("59850.5"),
            ),
        ),
    )
    worker.activity_reader.activities[address] = activity

    assert adapter_on(worker).execute(account.id.value) == activity


def test_the_market_prices_of_the_quotas_without_a_position_arrive_from_the_worker(worker: Worker) -> None:
    account = worker.saved_account()
    address = worker.vault[account.credentials.ciphertext][2].value("account_address")
    worker.activity_reader.activities[address] = an_activity()
    worker.markets[HYPERLIQUID].prices["SOL"] = Decimal("150.25")
    worker.ledger.quotas[account.id.value] = (AssetQuota(FlowId.new(), "SOL", Decimal(1), Decimal(100), 1),)

    assert adapter_on(worker).execute(account.id.value).marks == {"SOL": Decimal("150.25")}


def test_the_worker_no_longer_sends_the_movements_of_the_balance(worker: Worker) -> None:
    # ADR movimenti-del-conto-nel-registro-con-cursore: they enter the ledger with the executions.
    account = worker.saved_account()
    client = served_in_memory(create_worker_api(TOKEN, worker.for_tenant))

    answer = client.get(
        f"/tenants/{TENANT.value}/accounts/{account.id.value}/activity", headers={"Authorization": f"Bearer {TOKEN}"}
    )

    assert answer.status_code == httpx.codes.OK
    assert "movements" not in answer.json()


def test_an_account_of_another_tenant_is_not_found_by_the_worker(worker: Worker) -> None:
    theirs = worker.saved_account(TenantId.new())

    with pytest.raises(FlowAccountNotFoundError):
        adapter_on(worker).execute(theirs.id.value)


def test_an_exchange_the_worker_cannot_read_is_unavailable(worker: Worker) -> None:
    account = worker.saved_account()
    worker.activity_reader.reachable = False

    with pytest.raises(FlowExchangeUnavailableError):
        adapter_on(worker).execute(account.id.value)


def test_a_caller_without_the_token_is_refused_and_nothing_is_read(worker: Worker) -> None:
    account = worker.saved_account()

    with pytest.raises(FlowExchangeUnavailableError):
        adapter_on(worker, token=token_hex(16)).execute(account.id.value)


def test_a_worker_out_of_reach_is_an_exchange_that_cannot_be_read() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(REFUSED, request=request)

    client = httpx.Client(transport=httpx.MockTransport(refuse), base_url="http://worker")

    with pytest.raises(FlowExchangeUnavailableError):
        WorkerAccountActivityAdapter(client, TOKEN, TENANT).execute(uuid4())


@pytest.mark.parametrize(
    "body",
    [{"currency": "USDC"}, ["not", "a", "body"], {"balance": "many"}],
    ids=["missing fields", "not an object", "not a number"],
)
def test_an_answer_of_unexpected_shape_is_an_exchange_that_cannot_be_read(body: object) -> None:
    with pytest.raises(FlowExchangeUnavailableError):
        answering(200, body).execute(uuid4())


def test_an_answer_that_is_not_json_is_an_exchange_that_cannot_be_read() -> None:
    transport = httpx.MockTransport(lambda _: httpx.Response(200, text="<html>"))
    client = httpx.Client(transport=transport, base_url="http://worker")

    with pytest.raises(FlowExchangeUnavailableError):
        WorkerAccountActivityAdapter(client, TOKEN, TENANT).execute(uuid4())


def test_the_adapter_never_shows_its_token() -> None:
    assert TOKEN not in repr(answering(200, {}))


def test_a_refusal_of_the_worker_is_never_read_as_an_activity() -> None:
    body = {
        "currency": "USDC",
        "balance": "1",
        "available_margin": "1",
        "positions": [],
        "read_at": "2026-11-12T10:00:00+00:00",
    }

    with pytest.raises(FlowExchangeUnavailableError):
        answering(503, body).execute(uuid4())


def test_the_calls_declare_their_own_timeout() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(httpx.codes.OK, json=[])

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="http://worker")
    WorkerAccountActivityAdapter(client, TOKEN, TENANT).transfers(uuid4(), TimeWindow())

    (request,) = seen
    assert request.extensions["timeout"]["read"] == TIMEOUT_SECONDS
