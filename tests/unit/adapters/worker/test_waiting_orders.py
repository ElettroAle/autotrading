"""The API side and the worker side of the ending of the orders at limit still waiting, run against each other in
memory (ADR ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti: only the worker opens an account to cancel
them)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from secrets import token_hex
from uuid import UUID, uuid4

import httpx
import pytest

from autotrading.adapters.inbound.api.worker import create_worker_api
from autotrading.adapters.outbound.worker.waiting_orders import TIMEOUT_SECONDS, WorkerWaitingOrdersAdapter
from autotrading.application.flows.errors import FlowExchangeUnavailableError
from autotrading.application.orders.errors import OrderExchangeUnavailableError, OrderWorkerUnavailableError
from autotrading.domain.accounts.account import Account
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.flow_link import FlowLink
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.order import OrderOrigin, OrderSource, OrderStatus
from autotrading.domain.orders.protection_request import ProtectionRequest
from autotrading.domain.orders.waiting_order import WaitingOrder
from tests.fakes.waiting_orders import InMemoryWaitingOrderRepositoryAdapter
from tests.support.served_in_memory import served_in_memory
from tests.support.worker import TENANT, TOKEN, Worker

SENT_AT = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
FLOW = uuid4()
REFUSED = "connection refused"


@pytest.fixture
def worker() -> Worker:
    return Worker()


def adapter_on(worker: Worker, token: str = TOKEN) -> WorkerWaitingOrdersAdapter:
    return WorkerWaitingOrdersAdapter(served_in_memory(create_worker_api(TOKEN, worker.for_tenant)), token, TENANT)


def answering(status: int) -> WorkerWaitingOrdersAdapter:
    transport = httpx.MockTransport(lambda _: httpx.Response(status))
    return WorkerWaitingOrdersAdapter(httpx.Client(transport=transport, base_url="http://worker"), TOKEN, TENANT)


def a_waiting_opening(worker: Worker, account: Account, coin: str = "BTC") -> WaitingOrder:
    """An opening of the flow the worker has waiting on the book for the account."""
    source = OrderSource(OrderOrigin.FLOW, flow=FlowLink(FLOW, SENT_AT, coin))
    limit = LimitOrder(coin, Direction.LONG, Decimal("0.002"), Decimal(90000))
    protection = ProtectionRequest(None, None, Decimal(10), None)
    order = WaitingOrder(account.id.value, source, 2, limit, SENT_AT + timedelta(days=30), protection)
    InMemoryWaitingOrderRepositoryAdapter(worker.waiting_orders, TENANT).add(order)
    worker.order_exchange.resting[order.id] = limit
    return order


def waiting(worker: Worker) -> list[WaitingOrder]:
    return [order for _, order in worker.waiting_orders.orders]


def test_the_waiting_orders_of_a_flow_are_cancelled_with_nothing_sent_to_the_market(worker: Worker) -> None:
    order = a_waiting_opening(worker, worker.saved_account())

    adapter_on(worker).execute(FLOW)

    assert worker.order_exchange.limit_cancelled == [order.id]
    assert worker.order_exchange.sent == []
    assert waiting(worker) == []
    assert worker.orders.get(order.id).status is OrderStatus.CANCELLED


def test_the_worker_ends_the_waiting_orders_of_a_flow_with_the_rest_sent_to_the_market_when_asked_so(
    worker: Worker,
) -> None:
    order = a_waiting_opening(worker, worker.saved_account())
    client = served_in_memory(create_worker_api(TOKEN, worker.for_tenant))

    answer = client.post(
        f"/tenants/{TENANT.value}/waiting-orders/end",
        json={"flow_id": str(FLOW), "rest_at_market": True},
        headers={"Authorization": f"Bearer {TOKEN}"},
    )

    assert answer.status_code == httpx.codes.NO_CONTENT

    assert worker.order_exchange.limit_cancelled == [order.id]
    assert [(rest.coin, rest.size) for rest in worker.order_exchange.sent] == [("BTC", Decimal("0.002"))]
    assert waiting(worker) == []


def test_the_waiting_orders_of_an_asset_of_an_account_are_cancelled_alone(worker: Worker) -> None:
    account = worker.saved_account()
    btc, eth = a_waiting_opening(worker, account), a_waiting_opening(worker, account, "ETH")

    adapter_on(worker).cancel_on(account.id.value, "ETH")

    assert worker.order_exchange.limit_cancelled == [eth.id]
    assert waiting(worker) == [btc]


def test_a_flow_with_nothing_waiting_asks_nothing_of_the_exchange(worker: Worker) -> None:
    adapter_on(worker).execute(uuid4())

    assert worker.order_exchange.signers == []


def test_a_caller_without_the_token_is_refused_and_nothing_is_cancelled(worker: Worker) -> None:
    order = a_waiting_opening(worker, worker.saved_account())

    with pytest.raises(FlowExchangeUnavailableError):
        adapter_on(worker, token=token_hex(16)).execute(FLOW)

    assert waiting(worker) == [order]


def test_an_exchange_the_worker_cannot_reach_leaves_the_orders_waiting(worker: Worker) -> None:
    order = a_waiting_opening(worker, worker.saved_account())
    worker.order_exchange.reachable = False

    with pytest.raises(FlowExchangeUnavailableError):
        adapter_on(worker).execute(FLOW)

    assert waiting(worker) == [order]


def refusing_client() -> httpx.Client:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(REFUSED, request=request)

    return httpx.Client(transport=httpx.MockTransport(refuse), base_url="http://worker")


def test_a_worker_out_of_reach_is_an_exchange_that_cannot_be_reached_for_the_flows() -> None:
    adapter = WorkerWaitingOrdersAdapter(refusing_client(), TOKEN, TENANT)

    with pytest.raises(FlowExchangeUnavailableError) as cancellation:
        adapter.execute(uuid4())

    assert isinstance(cancellation.value.__cause__, httpx.ConnectError)


def test_a_worker_out_of_reach_is_a_worker_not_available_for_a_manual_closing() -> None:
    with pytest.raises(OrderWorkerUnavailableError):
        WorkerWaitingOrdersAdapter(refusing_client(), TOKEN, TENANT).cancel_on(uuid4(), "BTC")


@pytest.mark.parametrize("status", [httpx.codes.OK, httpx.codes.NOT_FOUND, httpx.codes.SERVICE_UNAVAILABLE])
def test_any_answer_but_the_empty_one_is_an_exchange_out_of_reach_for_the_flows(status: int) -> None:
    with pytest.raises(FlowExchangeUnavailableError):
        answering(status).execute(uuid4())


@pytest.mark.parametrize("status", [httpx.codes.OK, httpx.codes.NOT_FOUND])
def test_an_answer_the_adapter_does_not_expect_is_a_worker_not_available_for_a_manual_closing(status: int) -> None:
    with pytest.raises(OrderWorkerUnavailableError):
        answering(status).cancel_on(uuid4(), "BTC")


def test_an_exchange_the_worker_could_not_reach_stays_one_for_a_manual_closing() -> None:
    with pytest.raises(OrderExchangeUnavailableError):
        answering(httpx.codes.SERVICE_UNAVAILABLE).cancel_on(uuid4(), "BTC")


def test_the_adapter_never_shows_its_token() -> None:
    adapter = answering(httpx.codes.NO_CONTENT)

    assert TOKEN not in repr(adapter)
    assert str(TENANT.value) in repr(adapter)


def sent_by(call: str, *arguments: UUID | str) -> httpx.Request:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(httpx.codes.NO_CONTENT)

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="http://worker")
    getattr(WorkerWaitingOrdersAdapter(client, TOKEN, TENANT), call)(*arguments)
    (request,) = seen
    return request


def test_the_call_declares_its_own_timeout_and_names_the_tenant() -> None:
    request = sent_by("execute", FLOW)

    assert request.extensions["timeout"]["read"] == TIMEOUT_SECONDS
    assert request.url.path == f"/tenants/{TENANT.value}/waiting-orders/end"
    assert request.headers["Authorization"] == f"Bearer {TOKEN}"


def test_each_call_says_which_orders_end_and_that_nothing_goes_to_the_market() -> None:
    account_id = uuid4()

    assert sent_by("execute", FLOW).content == b'{"flow_id":"%s","rest_at_market":false}' % str(FLOW).encode()
    assert sent_by("cancel_on", account_id, "BTC").content == (
        b'{"account_id":"%s","asset":"BTC","rest_at_market":false}' % str(account_id).encode()
    )
