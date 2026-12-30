from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine

from autotrading.adapters.outbound.sqlalchemy.equity_reading_repository import (
    SqlAlchemyEquityReadingRepositoryAdapter,
    of_flow_query,
    reading_of,
    row_of,
)
from autotrading.application.flows.errors import EquityReadingNotRecordedError
from autotrading.domain.flows.equity_reading import EquityReading
from autotrading.domain.flows.statistics_period import TimeWindow
from autotrading.domain.tenancy.tenant_id import TenantId

READ_AT = datetime(2026, 11, 12, 10, 5, tzinfo=UTC)
TENANT = TenantId.new()
READING = EquityReading(uuid4(), READ_AT, Decimal("305.75"))


@pytest.fixture
def adapter() -> Iterator[SqlAlchemyEquityReadingRepositoryAdapter]:
    # A database that knows nothing of the platform refuses every statement.
    engine = create_engine("sqlite://")
    yield SqlAlchemyEquityReadingRepositoryAdapter(engine, TENANT)
    engine.dispose()


def test_a_value_is_saved_for_its_tenant_and_reads_back_the_same() -> None:
    row = row_of(READING, TENANT)

    assert row == {"tenant_id": TENANT.value, "flow_id": READING.flow_id, "read_at": READ_AT, "equity": READING.equity}
    assert reading_of(row) == READING


def test_the_values_of_a_window_are_read_from_the_oldest() -> None:
    text = str(of_flow_query(READING.flow_id, TimeWindow(READ_AT, READ_AT)))

    assert "equity_readings.flow_id = " in text
    assert "equity_readings.read_at >= " in text
    assert "equity_readings.read_at < " in text
    assert "ORDER BY equity_readings.read_at" in text


def test_a_value_the_database_refuses_raises_the_error_of_the_port(
    adapter: SqlAlchemyEquityReadingRepositoryAdapter,
) -> None:
    with pytest.raises(EquityReadingNotRecordedError):
        adapter.record((READING,))


def test_nothing_to_record_asks_the_database_nothing(adapter: SqlAlchemyEquityReadingRepositoryAdapter) -> None:
    adapter.record(())
