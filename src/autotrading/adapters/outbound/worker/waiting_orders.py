from collections.abc import Callable
from uuid import UUID

import httpx

from autotrading.application.flows.errors import FlowExchangeUnavailableError
from autotrading.application.orders.errors import OrderExchangeUnavailableError, OrderWorkerUnavailableError
from autotrading.domain.errors import AutotradingError
from autotrading.domain.tenancy.tenant_id import TenantId

# Ending an order cancels it, reads what it executed and may send what is left to the market: as long as a closing.
TIMEOUT_SECONDS = 40.0


class WorkerWaitingOrdersAdapter:
    """Asks the worker, over the internal network of the installation, to end the orders at limit still waiting on the
    exchange: only the worker opens an account to cancel them (ADR 0007, ADR
    ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti).

    Bound to the tenant of the request. A worker that cannot be reached, or cannot end them now, is an exchange that
    cannot be reached for the flows; for a manual closing it is a worker that is not available, and an exchange the
    worker could not reach stays an exchange that cannot be reached, as for the closing itself.
    """

    def __init__(self, client: httpx.Client, token: str, tenant_id: TenantId) -> None:
        self._client = client
        self._token = token
        self._tenant_id = tenant_id

    def __repr__(self) -> str:
        return f"WorkerWaitingOrdersAdapter(tenant_id={self._tenant_id.value})"

    def conclude(self, flow_id: UUID) -> None:
        self._end_for_flow(flow_id, rest_at_market=True)

    def cancel(self, flow_id: UUID) -> None:
        self._end_for_flow(flow_id, rest_at_market=False)

    def cancel_on(self, account_id: UUID, asset: str) -> None:
        orders: dict[str, str | bool] = {"account_id": str(account_id), "asset": asset, "rest_at_market": False}
        answer = self._end(orders, OrderWorkerUnavailableError)
        if answer == httpx.codes.SERVICE_UNAVAILABLE:
            raise OrderExchangeUnavailableError
        if answer != httpx.codes.NO_CONTENT:
            raise OrderWorkerUnavailableError

    def _end_for_flow(self, flow_id: UUID, *, rest_at_market: bool) -> None:
        answer = self._end({"flow_id": str(flow_id), "rest_at_market": rest_at_market}, FlowExchangeUnavailableError)
        if answer != httpx.codes.NO_CONTENT:
            raise FlowExchangeUnavailableError

    def _end(self, orders: dict[str, str | bool], unavailable: Callable[[], AutotradingError]) -> int:
        """The status the worker answers with."""
        path = f"/tenants/{self._tenant_id.value}/waiting-orders/end"
        try:
            response = self._client.post(
                path, json=orders, headers={"Authorization": f"Bearer {self._token}"}, timeout=TIMEOUT_SECONDS
            )
        except httpx.HTTPError as error:
            raise unavailable() from error
        return response.status_code
