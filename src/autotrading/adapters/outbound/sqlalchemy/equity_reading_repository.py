from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal
from typing import TypedDict, cast
from uuid import UUID

from sqlalchemy import Connection, Engine, RowMapping, Select, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from autotrading.adapters.outbound.sqlalchemy.tables import equity_readings
from autotrading.adapters.outbound.sqlalchemy.time_window import within
from autotrading.application.flows.errors import EquityReadingNotRecordedError
from autotrading.application.tenancy.errors import CrossTenantAccessError
from autotrading.domain.flows.equity_reading import EquityReading
from autotrading.domain.flows.statistics_period import TimeWindow
from autotrading.domain.tenancy.tenant_id import TenantId

KEY = ["flow_id", "read_at"]


class _ReadingRow(TypedDict):
    flow_id: UUID
    read_at: datetime
    equity: Decimal


class SqlAlchemyEquityReadingRepositoryAdapter:
    """The values of the flows of one tenant read between their cycles, under row level security (R2.2.8)."""

    def __init__(self, engine: Engine, tenant_id: TenantId) -> None:
        self._engine = engine
        self._tenant_id = tenant_id

    def record(self, readings: Sequence[EquityReading]) -> None:
        if not readings:
            return
        rows = [row_of(reading, self._tenant_id) for reading in readings]
        statement = insert(equity_readings).values(rows).on_conflict_do_nothing(index_elements=KEY)
        try:
            with self._transaction() as connection:
                connection.execute(statement)
        except IntegrityError as error:
            # The key (flow_id, tenant_id) of the flow admits only a flow of the tenant of the adapter.
            raise CrossTenantAccessError from error
        except SQLAlchemyError as error:
            raise EquityReadingNotRecordedError from error

    def of_flow(self, flow_id: UUID, window: TimeWindow) -> list[EquityReading]:
        with self._transaction() as connection:
            return [reading_of(row) for row in connection.execute(of_flow_query(flow_id, window)).mappings()]

    @contextmanager
    def _transaction(self) -> Iterator[Connection]:
        with self._engine.begin() as connection:
            # Local to the transaction: a pooled connection never carries the tenant of a previous request.
            connection.execute(select(func.set_config("app.tenant_id", str(self._tenant_id.value), True)))
            yield connection


def of_flow_query(flow_id: UUID, window: TimeWindow) -> Select[tuple[object, ...]]:
    return (
        select(equity_readings)
        .where(equity_readings.c.flow_id == flow_id, within(equity_readings.c.read_at, window))
        .order_by(equity_readings.c.read_at)
    )


def row_of(reading: EquityReading, tenant_id: TenantId) -> dict[str, object]:
    return {
        "tenant_id": tenant_id.value,
        "flow_id": reading.flow_id,
        "read_at": reading.read_at,
        "equity": reading.equity,
    }


def reading_of(columns: RowMapping | Mapping[str, object]) -> EquityReading:
    row = cast("_ReadingRow", columns)
    return EquityReading(flow_id=row["flow_id"], read_at=row["read_at"], equity=row["equity"])
