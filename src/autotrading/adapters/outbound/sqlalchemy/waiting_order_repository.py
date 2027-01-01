from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal
from typing import TypedDict, cast
from uuid import UUID

from sqlalchemy import ColumnElement, Connection, Engine, delete, func, insert, select, update
from sqlalchemy.exc import IntegrityError

from autotrading.adapters.outbound.sqlalchemy.order_repository import source_columns
from autotrading.adapters.outbound.sqlalchemy.tables import flows, waiting_orders
from autotrading.application.tenancy.errors import CrossTenantAccessError
from autotrading.domain.accounts.account_id import AccountId
from autotrading.domain.orders.client_order_id import ClientOrderId
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.flow_link import FlowLink
from autotrading.domain.orders.flow_order import FlowOpening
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
    quota_entry_price: Decimal | None
    leverage: int
    size: Decimal
    price: Decimal
    filled_size: Decimal
    expires_at: datetime
    protection_stop: Decimal | None
    protection_target: Decimal | None
    default_stop_percent: Decimal | None
    default_take_profit_percent: Decimal | None
    following_value: Decimal | None
    following_leverage: int | None
    closes_part: bool


class SqlAlchemyWaitingOrderRepositoryAdapter:
    """The orders at limit the platform has waiting on the exchange for one tenant, under row level security (R1.5.6,
    ADR ordine-a-limite-in-attesa-registrato-dalla-piattaforma), and the names of its flows for the notices of the
    orders concluded (ADR ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti).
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

    def has_waiting_orders(self, account_id: AccountId) -> bool:
        """Whether an order of the account waits, as the accounts context asks before changing its margin (R6.3.6)."""
        return bool(self.of_account(account_id.value))

    def waiting_of_flow(self, flow_id: UUID) -> tuple[WaitingOrder, ...]:
        return self._waiting_where(waiting.flow_id == flow_id)

    def record_filled(self, order_id: ClientOrderId, filled_size: Decimal) -> None:
        statement = update(waiting_orders).where(waiting.id == order_id.value).values(filled_size=filled_size)
        with self._transaction() as connection:
            connection.execute(statement)

    def follow_with(self, order_id: ClientOrderId, opening: FlowOpening) -> None:
        statement = update(waiting_orders).where(waiting.id == order_id.value).values(following_columns(opening))
        with self._transaction() as connection:
            connection.execute(statement)

    def flow_name(self, flow_id: UUID) -> str | None:
        with self._transaction() as connection:
            return connection.execute(select(flows.c.name).where(flows.c.id == flow_id)).scalar_one_or_none()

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


def following_columns(opening: FlowOpening | None) -> dict[str, object]:
    """The opening that follows a closing: its value, its leverage and, in the columns of the protection, its own."""
    if opening is None:
        return {"following_value": None, "following_leverage": None}
    return {
        "following_value": opening.value,
        "following_leverage": opening.leverage,
        **protection_columns(opening.protection),
    }


def protection_columns(protection: ProtectionRequest | None) -> dict[str, object]:
    return {
        "protection_stop": None if protection is None else protection.stop,
        "protection_target": None if protection is None else protection.target,
        "default_stop_percent": None if protection is None else protection.default_stop_percent,
        "default_take_profit_percent": None if protection is None else protection.default_take_profit_percent,
    }


def row_of(order: WaitingOrder, tenant_id: TenantId) -> dict[str, object]:
    limit, source = order.order, order.source
    return {
        "id": order.id.value,
        "tenant_id": tenant_id.value,
        "account_id": order.account_id,
        **source_columns(source),
        "coin": limit.coin,
        "direction": limit.direction.value,
        "reduce_only": limit.reduce_only,
        "quota_entry_price": limit.quota_entry_price,
        "leverage": order.leverage,
        "size": limit.size,
        "price": limit.price,
        "filled_size": order.filled_size,
        "expires_at": order.expires_at,
        **protection_columns(order.protection),
        **following_columns(order.following),
        "closes_part": order.closes_part,
    }


def waiting_order_of(row: _WaitingOrderRow) -> WaitingOrder:
    limit = LimitOrder(
        row["coin"],
        Direction(row["direction"]),
        row["size"],
        row["price"],
        reduce_only=row["reduce_only"],
        id=ClientOrderId(row["id"]),
        quota_entry_price=row["quota_entry_price"],
    )
    following = _following_of(row, limit)
    return WaitingOrder(
        row["account_id"],
        _source_of(row),
        row["leverage"],
        limit,
        row["expires_at"],
        None if following is not None else _protection_of(row),
        row["filled_size"],
        following,
        closes_part=row["closes_part"],
    )


def _following_of(row: _WaitingOrderRow, closing: LimitOrder) -> FlowOpening | None:
    """The opening a closing carries, on the side opposite to the position it closes."""
    value, leverage, protection = row["following_value"], row["following_leverage"], _protection_of(row)
    if value is None or leverage is None or protection is None:
        return None
    # A closing of a quota is sent on the side it goes to, which is the side of the opening that follows it (R1.1.10).
    side = closing.direction.opposite if closing.quota_entry_price is None else closing.direction
    return FlowOpening(closing.coin, side, value, leverage, protection)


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
