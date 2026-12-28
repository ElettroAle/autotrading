"""R7.2.4: the updates of the automatic universes as the adapter of PostgreSQL saves and reads them."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine

from autotrading.adapters.outbound.sqlalchemy.flow_universes import SqlAlchemyFlowUniverseRepositoryAdapter, update_of
from autotrading.application.tenancy.errors import CrossTenantAccessError
from autotrading.domain.flows.asset_universe import UniverseUpdate
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.support.flows import a_flow

# The engine never connects: these tests stop before the database.
ENGINE = create_engine("postgresql+psycopg://nobody@unreachable.invalid/none")
AT = datetime(2025, 12, 22, tzinfo=UTC)


def test_a_row_reads_as_the_update_with_its_lists() -> None:
    row = {"updated_at": AT, "assets": ["BTC", "SUI"], "entered": ["SUI"], "exited": ["ARB"]}

    assert update_of(row) == UniverseUpdate(AT, ("BTC", "SUI"), ("SUI",), ("ARB",))  # type: ignore[arg-type]  # a dict stands for the row mapping


def test_the_update_of_a_flow_of_another_tenant_never_reaches_the_database() -> None:
    adapter = SqlAlchemyFlowUniverseRepositoryAdapter(ENGINE, TenantId.new())

    with pytest.raises(CrossTenantAccessError):
        adapter.add(a_flow(TenantId.new()), UniverseUpdate(AT, ("BTC",), ("BTC",), ()))
