"""The closings recorded without their flow, and the readings of orders, executions and totals of a flow, for the
integration tests of the migrations that bring them back to their flow (Bug 684, ADR
riparazione-delle-chiusure-attribuite-a-un-altro-flusso; Bug 835, ADR
riparazione-delle-chiusure-manuali-non-attribuite).
"""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import Engine, Executable, RowMapping, func, select

from autotrading.adapters.outbound.sqlalchemy.account_repository import SqlAlchemyAccountRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.flow_ledger import SqlAlchemyFlowLedgerAdapter
from autotrading.adapters.outbound.sqlalchemy.tables import account_fills, orders
from autotrading.adapters.outbound.sqlalchemy.tenant_repository import SqlAlchemyTenantRepositoryAdapter
from autotrading.domain.accounts.sealed_credentials import SealedCredentials
from autotrading.domain.flows.closed_position import ClosedPosition, CloseReason, PositionEnd
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.ledger import Execution, FlowTotals
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.execution import Execution as OrderExecution
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.order import Order, OrderOrigin, OrderRequest, OrderSource
from autotrading.domain.orders.slippage import Slippage
from autotrading.domain.tenancy.tenant import Tenant
from autotrading.domain.tenancy.tenant_id import TenantId
from autotrading.domain.tenancy.user_id import UserId
from tests.support.accounts import an_account

OPENED_AT = datetime(2026, 11, 21, 13, 41, 18, 120000, tzinfo=UTC)
SIZE = Decimal("0.00298")


def an_account_of_a_new_tenant(database: Engine) -> tuple[TenantId, UUID]:
    """An account of its own tenant, saved in the database."""
    tenant = Tenant.found_for(UserId(f"oid-{uuid4()}"))
    SqlAlchemyTenantRepositoryAdapter(database).add(tenant)
    account = an_account(tenant.id, f"conto-{uuid4()}", SealedCredentials(1, b"\x00sealed"))
    SqlAlchemyAccountRepositoryAdapter(database, tenant.id).add(account)
    return tenant.id, account.id.value


def a_closing(account_id: UUID, asset: str, executed_at: datetime) -> Order:
    """A closing at a command of the user, recorded without a flow."""
    market_order = MarketOrder(asset, Direction.LONG, SIZE, Slippage.default(), reduce_only=True)
    request = OrderRequest(account_id, OrderSource(OrderOrigin.MANUAL, "oid-anna"), 2, market_order)
    return Order.executed(request, OrderExecution(SIZE, Decimal(84000), Decimal("0.11"), Decimal("-1.2"), executed_at))


def an_execution(fill_id: str, order_id: UUID, asset: str, size: Decimal, executed_at: datetime) -> Execution:
    return Execution(
        fill_id=fill_id,
        exchange_order_id=f"o-{fill_id}",
        order_id=order_id,
        asset=asset,
        size=size,
        price=Decimal(84000),
        fee=Decimal("0.05"),
        realized_pnl=Decimal("-0.6") if size < 0 else Decimal(0),
        start_position=-size if size < 0 else Decimal(0),
        liquidation=False,
        executed_at=executed_at,
    )


def a_closed_position(flow: Flow, asset: str, closed_at: datetime, reason: CloseReason) -> ClosedPosition:
    return ClosedPosition(
        tenant_id=flow.tenant_id,
        flow_id=flow.id,
        asset=asset,
        side=TradeSide.LONG,
        leverage=2,
        margin=Decimal(125),
        opening=PositionEnd(Decimal(84100), OPENED_AT, OPENED_AT),
        closing=PositionEnd(Decimal(84000), closed_at),
        fees=Decimal("0.21"),
        reason=reason,
    )


def rows(database: Engine, tenant_id: TenantId, statement: Executable) -> list[RowMapping]:
    with database.begin() as connection:
        connection.execute(select(func.set_config("app.tenant_id", str(tenant_id.value), True)))
        return list(connection.execute(statement).mappings())


def flow_of_order(database: Engine, tenant_id: TenantId, order_id: UUID) -> UUID | None:
    (row,) = rows(database, tenant_id, select(orders.c.flow_id).where(orders.c.id == order_id))
    flow_id: UUID | None = row["flow_id"]
    return flow_id


def flows_of_executions(database: Engine, tenant_id: TenantId, order_id: UUID) -> list[tuple[UUID | None, str]]:
    statement = (
        select(account_fills.c.flow_id, account_fills.c.kind)
        .where(account_fills.c.order_id == order_id)
        .order_by(account_fills.c.fill_id)
    )
    return [(row["flow_id"], row["kind"]) for row in rows(database, tenant_id, statement)]


def totals(database: Engine, flow: Flow) -> FlowTotals:
    return SqlAlchemyFlowLedgerAdapter(database, flow.tenant_id).totals_of((flow.id,))[flow.id]


def summed_again(database: Engine, flow: Flow) -> bool:
    """Whether the totals of the flow are those its ledger sums to; a position of zero is no position."""
    kept = totals(database, flow)
    summed = SqlAlchemyFlowLedgerAdapter(database, flow.tenant_id).recomputed_totals(FlowId(flow.id.value))
    return (kept.realized_pnl, kept.fees, kept.funding, _held(kept)) == (
        summed.realized_pnl,
        summed.fees,
        summed.funding,
        _held(summed),
    )


def _held(flow_totals: FlowTotals) -> dict[str, Decimal]:
    return {asset: size for asset, size in flow_totals.positions.items() if size != 0}
