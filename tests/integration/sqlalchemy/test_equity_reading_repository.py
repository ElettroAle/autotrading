"""The values of the flows between their cycles on a real PostgreSQL (R2.2.8, ADR
valore-dei-flussi-registrato-dal-controllo-dei-conti)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine, func, select, text

from autotrading.adapters.outbound.sqlalchemy.account_repository import SqlAlchemyAccountRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.equity_reading_repository import (
    SqlAlchemyEquityReadingRepositoryAdapter,
)
from autotrading.adapters.outbound.sqlalchemy.flow_repository import SqlAlchemyFlowRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.tenant_repository import SqlAlchemyTenantRepositoryAdapter
from autotrading.application.tenancy.errors import CrossTenantAccessError
from autotrading.domain.accounts.sealed_credentials import SealedCredentials
from autotrading.domain.flows.equity_reading import EquityReading
from autotrading.domain.flows.statistics_period import TimeWindow
from autotrading.domain.tenancy.tenant import Tenant
from autotrading.domain.tenancy.tenant_id import TenantId
from autotrading.domain.tenancy.user_id import UserId
from tests.support.accounts import an_account
from tests.support.flows import a_flow

pytestmark = pytest.mark.integration

READ_AT = datetime(2026, 12, 12, 10, 5, tzinfo=UTC)
EVERY_READING = TimeWindow(None, None)


def new_flow(database: Engine) -> tuple[TenantId, UUID]:
    tenant = Tenant.found_for(UserId(f"oid-{uuid4()}"))
    SqlAlchemyTenantRepositoryAdapter(database).add(tenant)
    account = an_account(tenant.id, f"conto-{uuid4()}", SealedCredentials(1, b"\x00sealed"))
    SqlAlchemyAccountRepositoryAdapter(database, tenant.id).add(account)
    flow = a_flow(tenant.id, name=f"flusso-{uuid4()}", account_id=account.id.value)
    SqlAlchemyFlowRepositoryAdapter(database, tenant.id).add(flow)
    return tenant.id, flow.id.value


def test_the_values_read_back_from_the_oldest_across_the_months_without_rounding(database: Engine) -> None:
    tenant_id, flow_id = new_flow(database)
    readings = SqlAlchemyEquityReadingRepositoryAdapter(database, tenant_id)
    instants = [datetime(2031, 2, 1, tzinfo=UTC), READ_AT, datetime(2027, 1, 1, tzinfo=UTC)]
    values = [EquityReading(flow_id, instant, Decimal("300.123456789")) for instant in instants]

    readings.record(values)
    readings.record(values)

    assert readings.of_flow(flow_id, EVERY_READING) == sorted(values, key=lambda value: value.read_at)


def test_a_window_reads_from_its_start_included_to_its_end_excluded(database: Engine) -> None:
    tenant_id, flow_id = new_flow(database)
    readings = SqlAlchemyEquityReadingRepositoryAdapter(database, tenant_id)
    values = [EquityReading(flow_id, READ_AT + timedelta(days=days), Decimal(300)) for days in range(4)]
    readings.record(values)

    window = TimeWindow(values[1].read_at, values[3].read_at)

    assert readings.of_flow(flow_id, window) == values[1:3]


def test_a_tenant_never_sees_nor_writes_the_values_of_another(database: Engine) -> None:
    tenant_id, flow_id = new_flow(database)
    other_tenant, _ = new_flow(database)
    SqlAlchemyEquityReadingRepositoryAdapter(database, tenant_id).record(
        (EquityReading(flow_id, READ_AT, Decimal(300)),)
    )
    other = SqlAlchemyEquityReadingRepositoryAdapter(database, other_tenant)

    assert other.of_flow(flow_id, EVERY_READING) == []
    with pytest.raises(CrossTenantAccessError):
        other.record((EquityReading(flow_id, READ_AT + timedelta(minutes=5), Decimal(1)),))
    with database.connect() as connection:
        connection.execute(select(func.set_config("app.tenant_id", str(other_tenant.value), True)))
        assert connection.execute(text("SELECT count(*) FROM equity_readings")).scalar() == 0
