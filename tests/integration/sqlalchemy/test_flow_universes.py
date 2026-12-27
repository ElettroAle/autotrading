"""The updates of the automatic universes of the flows under row level security; the flow in force reads the assets of
the latest (R7.2.4, ADR universo-automatico-degli-asset-per-volume)."""

from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import Engine

from autotrading.adapters.outbound.sqlalchemy.account_repository import SqlAlchemyAccountRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.flow_repository import SqlAlchemyFlowRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.flow_universes import SqlAlchemyFlowUniverseRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.tenant_repository import SqlAlchemyTenantRepositoryAdapter
from autotrading.application.tenancy.errors import CrossTenantAccessError
from autotrading.domain.accounts.sealed_credentials import SealedCredentials
from autotrading.domain.flows.asset_universe import AssetUniverse, UniverseUpdate
from autotrading.domain.flows.flow import Flow
from autotrading.domain.tenancy.tenant import Tenant
from autotrading.domain.tenancy.user_id import UserId
from tests.support.accounts import an_account
from tests.support.flows import a_configuration, a_flow

pytestmark = pytest.mark.integration

FIRST = UniverseUpdate(datetime(2025, 12, 15, tzinfo=UTC), ("BTC", "ARB"), ("BTC", "ARB"), ())
SECOND = UniverseUpdate(datetime(2025, 12, 22, tzinfo=UTC), ("BTC", "SUI"), ("SUI",), ("ARB",))


def new_flow(database: Engine) -> Flow:
    tenant = Tenant.found_for(UserId(f"oid-{uuid4()}"))
    SqlAlchemyTenantRepositoryAdapter(database).add(tenant)
    account = an_account(tenant.id, f"conto-{uuid4()}", SealedCredentials(1, b"\x00sealed"))
    SqlAlchemyAccountRepositoryAdapter(database, tenant.id).add(account)
    configuration = replace(a_configuration(), assets=(), asset_universe=AssetUniverse(size=2))
    flow = a_flow(tenant.id, name=f"flusso-{uuid4()}", account_id=account.id.value, configuration=configuration)
    SqlAlchemyFlowRepositoryAdapter(database, tenant.id).add(flow)
    return flow


def test_a_flow_without_updates_has_no_universe_and_no_assets(database: Engine) -> None:
    flow = new_flow(database)

    assert SqlAlchemyFlowUniverseRepositoryAdapter(database, flow.tenant_id).latest(flow.id) is None
    assert SqlAlchemyFlowRepositoryAdapter(database, flow.tenant_id).get(flow.id).configuration.assets == ()


def test_the_latest_update_is_the_universe_in_force_and_gives_its_assets_to_the_flow(database: Engine) -> None:
    flow = new_flow(database)
    universes = SqlAlchemyFlowUniverseRepositoryAdapter(database, flow.tenant_id)

    universes.add(flow, FIRST)
    universes.add(flow, SECOND)

    assert universes.latest(flow.id) == SECOND
    flows = SqlAlchemyFlowRepositoryAdapter(database, flow.tenant_id)
    assert flows.get(flow.id).configuration.assets == ("BTC", "SUI")
    assert [each.configuration.assets for each in flows.list() if each.id == flow.id] == [("BTC", "SUI")]


def test_the_universe_of_another_tenant_is_neither_read_nor_written(database: Engine) -> None:
    flow, other = new_flow(database), new_flow(database)
    SqlAlchemyFlowUniverseRepositoryAdapter(database, flow.tenant_id).add(flow, FIRST)
    stranger = SqlAlchemyFlowUniverseRepositoryAdapter(database, other.tenant_id)

    assert stranger.latest(flow.id) is None
    with pytest.raises(CrossTenantAccessError):
        stranger.add(flow, SECOND)
