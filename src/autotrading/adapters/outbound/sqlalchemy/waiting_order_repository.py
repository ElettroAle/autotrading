from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal
from typing import TypedDict, cast
from uuid import UUID

from sqlalchemy import ColumnElement, Connection, Engine, delete, func, insert, select, update
from sqlalchemy.exc import IntegrityError

from autotrading.adapters.outbound.sqlalchemy.tables import waiting_orders
from autotrading.application.tenancy.errors import CrossTenantAccessError
from autotrading.domain.orders.client_order_id import ClientOrderId
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.flow_link import FlowLink
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.order import OrderOrigin, OrderSource
from autotrading.domain.orders.protection_request import ProtectionRequest
from autotrading.domain.orders.waiting_order import WaitingOrder
from autotrading.domain.tenancy.tenant_id import TenantId

waiting = waiting_orders.c


class _WaitingOrderRow(TypedDict):
    """A row of the orders waiting on the exchange, as the database gives it back."""

    id: UUID
    account_id: UUID
    origin: str
    user_id: str | None
    flow_id: UUID | None
    cycle_planned_at: datetime | None
    decision_asset: str | None
    coin: str
    direction: str
    reduce_only: bool
    leverage: int
    size: Decimal
    price: Decimal
    filled_size: Decimal
    expires_at: datetime
    protection_stop: Decimal | None
    protection_target: Decimal | None
    default_stop_percent: Decimal | None
    default_take_profit_percent: Decimal | None


class SqlAlchemyWaitingOrderRepositoryAdapter:
    """The orders at limit the platform has waiting on the exchange for one tenant, under row level security (R1.5.6,
    ADR ordine-a-limite-in-attesa-registrato-dalla-piattaforma).
    """

    def __init__(self, engine: Engine, tenant_id: TenantId) -> None:
        self._engine = engine
        self._tenant_id = tenant_id

    def add(self, order: WaitingOrder) -> None:
        try:
            with self._transaction() as connection:
                connection.execute(insert(waiting_orders).values(row_of(order, self._tenant_id)))
        except IntegrityError as error:
            # The keys of the account and of the flow admit only those of the tenant of the adapter.
            raise CrossTenantAccessError from error

    def of_account(self, account_id: UUID) -> tuple[WaitingOrder, ...]:
        return self._waiting_where(waiting.account_id == account_id)

    def of_flow(self, flow_id: UUID) -> tuple[WaitingOrder, ...]:
        return self._waiting_where(waiting.flow_id == flow_id)

    def record_filled(self, order_id: ClientOrderId, filled_size: Decimal) -> None:
        statement = update(waiting_orders).where(waiting.id == order_id.value).values(filled_size=filled_size)
        with self._transaction() as connection:
            connection.execute(statement)

    def remove(self, order_id: ClientOrderId) -> None:
        with self._transaction() as connection:
            connection.execute(delete(waiting_orders).where(waiting.id == order_id.value))

    def _waiting_where(self, condition: ColumnElement[bool]) -> tuple[WaitingOrder, ...]:
        query = select(waiting_orders).where(condition).order_by(waiting.placed_at, waiting.id)
        with self._transaction() as connection:
            rows = connection.execute(query).mappings().all()
        return tuple(waiting_order_of(cast("_WaitingOrderRow", row)) for row in rows)

    @contextmanager
    def _transaction(self) -> Iterator[Connection]:
        with self._engine.begin() as connection:
            # Local to the transaction: a pooled connection never carries the tenant of a previous request.
            connection.execute(select(func.set_config("app.tenant_id", str(self._tenant_id.value), True)))
            yield connection


def row_of(order: WaitingOrder, tenant_id: TenantId) -> dict[str, object]:
    limit, source, protection = order.order, order.source, order.protection
    link = source.flow
    return {
        "id": order.id.value,
        "tenant_id": tenant_id.value,
        "account_id": order.account_id,
        "origin": source.origin.name,
        "user_id": source.user_id,
        # The flow of a cycle, or the one a closing of a flow closes; only an order of a cycle has cycle and decision.
        "flow_id": source.flow_id,
        "cycle_planned_at": None if link is None else link.cycle_planned_at,
        "decision_asset": None if link is None else link.decision_asset,
        "coin": limit.coin,
        "direction": limit.direction.value,
        "reduce_only": limit.reduce_only,
        "leverage": order.leverage,
        "size": limit.size,
        "price": limit.price,
        "filled_size": order.filled_size,
        "expires_at": order.expires_at,
        "protection_stop": None if protection is None else protection.stop,
        "protection_target": None if protection is None else protection.target,
        "default_stop_percent": None if protection is None else protection.default_stop_percent,
        "default_take_profit_percent": None if protection is None else protection.default_take_profit_percent,
    }


def waiting_order_of(row: _WaitingOrderRow) -> WaitingOrder:
    limit = LimitOrder(
        row["coin"],
        Direction(row["direction"]),
        row["size"],
        row["price"],
        reduce_only=row["reduce_only"],
        id=ClientOrderId(row["id"]),
    )
    return WaitingOrder(
        row["account_id"],
        _source_of(row),
        row["leverage"],
        limit,
        row["expires_at"],
        _protection_of(row),
        row["filled_size"],
    )


def _source_of(row: _WaitingOrderRow) -> OrderSource:
    origin, flow_id, planned_at = OrderOrigin[row["origin"]], row["flow_id"], row["cycle_planned_at"]
    if flow_id is None:
        return OrderSource(origin, row["user_id"])
    if planned_at is None:
        return OrderSource(origin, row["user_id"], closing_flow_id=flow_id)
    return OrderSource(origin, row["user_id"], flow=FlowLink(flow_id, planned_at, row["decision_asset"] or row["coin"]))


def _protection_of(row: _WaitingOrderRow) -> ProtectionRequest | None:
    """Only an opening carries the protection its executions get, and every protection has its default stop."""
    default_stop = row["default_stop_percent"]
    if default_stop is None:
        return None
    return ProtectionRequest(
        row["protection_stop"], row["protection_target"], default_stop, row["default_take_profit_percent"]
    )
