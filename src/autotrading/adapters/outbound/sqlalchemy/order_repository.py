from sqlalchemy import Engine, func, insert, select

from autotrading.adapters.outbound.sqlalchemy.tables import orders
from autotrading.domain.orders.order import Order, OrderSource
from autotrading.domain.tenancy.tenant_id import TenantId


class SqlAlchemyOrderRepositoryAdapter:
    """Bound to the tenant of the request: every transaction declares it, and row level security does the rest."""

    def __init__(self, engine: Engine, tenant_id: TenantId) -> None:
        self._engine = engine
        self._tenant_id = tenant_id

    def add(self, order: Order) -> None:
        with self._engine.begin() as connection:
            # Local to the transaction: a pooled connection never carries the tenant of a previous request.
            connection.execute(select(func.set_config("app.tenant_id", str(self._tenant_id.value), True)))
            connection.execute(insert(orders).values(_row_of(order, self._tenant_id)))


def _row_of(order: Order, tenant_id: TenantId) -> dict[str, object]:
    request, market_order = order.request, order.request.market_order
    source = order.request.source
    execution, rejection = order.execution, order.rejection
    return {
        "id": order.id.value,
        "tenant_id": tenant_id.value,
        "account_id": request.account_id,
        **source_columns(source),
        "coin": market_order.coin,
        "direction": market_order.direction.value,
        "reduce_only": market_order.reduce_only,
        "quota_entry_price": market_order.quota_entry_price,
        "leverage": request.leverage,
        "requested_size": market_order.size,
        "slippage": market_order.slippage.fraction,
        "status": order.status.name,
        "filled_size": None if execution is None else execution.filled_size,
        "average_price": None if execution is None else execution.average_price,
        "fee": None if execution is None else execution.fee,
        "realized_pnl": None if execution is None else execution.realized_pnl,
        "executed_at": None if execution is None else execution.executed_at,
        "rejection_reason": None if rejection is None else rejection.reason.name,
        "exchange_message": None if rejection is None else rejection.exchange_message,
        "limit_price": request.limit_price,
    }


def source_columns(source: OrderSource) -> dict[str, object]:
    link = source.flow
    return {
        "origin": source.origin.name,
        "user_id": source.user_id,
        # The flow of a cycle, or the one a closing of a flow closes; only an order of a cycle has cycle and decision.
        "flow_id": source.flow_id,
        "cycle_planned_at": None if link is None else link.cycle_planned_at,
        "decision_asset": None if link is None else link.decision_asset,
    }
