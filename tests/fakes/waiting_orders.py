"""Fake of the orders at limit the platform has waiting: those of every tenant, bound to one per request."""

from collections.abc import Callable
from decimal import Decimal
from uuid import UUID

from autotrading.domain.accounts.account_id import AccountId
from autotrading.domain.orders.client_order_id import ClientOrderId
from autotrading.domain.orders.flow_order import FlowOpening
from autotrading.domain.orders.waiting_order import WaitingOrder
from autotrading.domain.tenancy.tenant_id import TenantId

_NO_FLOWS: dict[UUID, str] = {}


class WaitingOrderStore:
    """The orders waiting now, and every order ever added: a removed one is gone, as in the database."""

    def __init__(self, flow_name_of: Callable[[UUID], str | None] = _NO_FLOWS.get) -> None:
        self.orders: list[tuple[TenantId, WaitingOrder]] = []
        self.added: list[WaitingOrder] = []
        # The names of the flows, as the real adapter reads them from their table.
        self.flow_name_of = flow_name_of


class InMemoryWaitingOrderRepositoryAdapter:
    """Bound to one tenant, like the real adapter under row level security."""

    def __init__(self, store: WaitingOrderStore, tenant_id: TenantId) -> None:
        self._store = store
        self._tenant_id = tenant_id

    def add(self, order: WaitingOrder) -> None:
        self._store.orders.append((self._tenant_id, order))
        self._store.added.append(order)

    def of_account(self, account_id: UUID) -> tuple[WaitingOrder, ...]:
        return tuple(order for order in self._own() if order.account_id == account_id)

    def has_waiting_orders(self, account_id: AccountId) -> bool:
        return bool(self.of_account(account_id.value))

    def waiting_of_flow(self, flow_id: UUID) -> tuple[WaitingOrder, ...]:
        return tuple(order for order in self._own() if order.flow_id == flow_id)

    def record_filled(self, order_id: ClientOrderId, filled_size: Decimal) -> None:
        self._store.orders[:] = [
            (tenant_id, order.filled(filled_size) if self._is(tenant_id, order, order_id) else order)
            for tenant_id, order in self._store.orders
        ]

    def follow_with(self, order_id: ClientOrderId, opening: FlowOpening) -> None:
        self._store.orders[:] = [
            (tenant_id, order.followed_by(opening) if self._is(tenant_id, order, order_id) else order)
            for tenant_id, order in self._store.orders
        ]

    def flow_name(self, flow_id: UUID) -> str | None:
        return self._store.flow_name_of(flow_id)

    def remove(self, order_id: ClientOrderId) -> None:
        self._store.orders[:] = [
            (tenant_id, order) for tenant_id, order in self._store.orders if not self._is(tenant_id, order, order_id)
        ]

    def _own(self) -> list[WaitingOrder]:
        return [order for tenant_id, order in self._store.orders if tenant_id == self._tenant_id]

    def _is(self, tenant_id: TenantId, order: WaitingOrder, order_id: ClientOrderId) -> bool:
        return tenant_id == self._tenant_id and order.id == order_id
