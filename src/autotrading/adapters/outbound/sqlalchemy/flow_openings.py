from collections.abc import Sequence
from decimal import Decimal

from sqlalchemy import Connection, Engine, RowMapping, Select, func, select

from autotrading.adapters.outbound.sqlalchemy.tables import orders
from autotrading.domain.flows.closed_position import PositionEnd
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.stop_outcome import PositionOpening
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.tenancy.tenant_id import TenantId

EXECUTED = ("FILLED", "PARTIALLY_FILLED")


class SqlAlchemyFlowOpeningsAdapter:
    """The openings of the flows of one tenant, read from the orders the platform recorded (ADR 0055, ADR 0050).

    A flow opens and closes a position whole (R1.4.4): its last executed opening on an asset is the one still open.
    An opening executed in more orders of its cycle, the part at limit and the rest at market, is one position
    (ADR apertura-del-flusso-come-somma-degli-ordini-dello-stesso-ciclo).
    """

    def __init__(self, engine: Engine, tenant_id: TenantId) -> None:
        self._engine = engine
        self._tenant_id = tenant_id

    def last_opening(self, flow_id: FlowId, asset: str) -> PositionOpening | None:
        with self._engine.begin() as connection:
            # Local to the transaction: a pooled connection never carries the tenant of a previous request.
            connection.execute(select(func.set_config("app.tenant_id", str(self._tenant_id.value), True)))
            last = connection.execute(_last_opening_query(flow_id, asset)).mappings().one_or_none()
            if last is None:
                return None
            parts = _parts_of(connection, last)
        return _opening_of(parts)


def _executed_openings(flow_id: FlowId, asset: str) -> Select[tuple[object, ...]]:
    return select(orders).where(
        orders.c.flow_id == flow_id.value,
        orders.c.coin == asset,
        orders.c.reduce_only.is_(False),
        # The closing of a quota is not reduce only, and is no opening (R1.1.10).
        orders.c.quota_entry_price.is_(None),
        orders.c.status.in_(EXECUTED),
    )


def _last_opening_query(flow_id: FlowId, asset: str) -> Select[tuple[object, ...]]:
    return _executed_openings(flow_id, asset).order_by(orders.c.executed_at.desc()).limit(1)


def _parts_of(connection: Connection, last: RowMapping) -> Sequence[RowMapping]:
    """The executed openings of the cycle and side of the last one; an order outside any cycle is an opening alone."""
    if last["cycle_planned_at"] is None:
        return [last]
    query = _executed_openings(FlowId(last["flow_id"]), last["coin"]).where(
        orders.c.cycle_planned_at == last["cycle_planned_at"],
        orders.c.direction == last["direction"],
    )
    return connection.execute(query).mappings().all()


def _opening_of(parts: Sequence[RowMapping]) -> PositionOpening:
    """The parts of one opening as a single one: margin and fees added, the price averaged by the size executed, the
    instant of the first execution, the side and leverage of the latest.
    """
    latest = max(parts, key=lambda part: part["executed_at"])
    size = sum((part["filled_size"] for part in parts), Decimal(0))
    value = sum((part["filled_size"] * part["average_price"] for part in parts), Decimal(0))
    margin = sum((part["filled_size"] * part["average_price"] / part["leverage"] for part in parts), Decimal(0))
    fee = sum((part["fee"] for part in parts), Decimal(0))
    started_at = min(part["executed_at"] for part in parts)
    end = PositionEnd(value / size, started_at, latest["cycle_planned_at"])
    return PositionOpening(TradeSide(latest["direction"]), latest["leverage"], margin, end, fee)
