"""The cutoffs a tenant declares for models, under row level security (R4.2.5)."""

from datetime import date
from uuid import uuid4

import pytest
from sqlalchemy import Engine

from autotrading.adapters.outbound.sqlalchemy.model_cutoff_repository import SqlAlchemyModelCutoffRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.tenant_repository import SqlAlchemyTenantRepositoryAdapter
from autotrading.domain.tenancy.tenant import Tenant
from autotrading.domain.tenancy.tenant_id import TenantId
from autotrading.domain.tenancy.user_id import UserId

pytestmark = pytest.mark.integration


def new_tenant(database: Engine) -> TenantId:
    tenant = Tenant.found_for(UserId(f"oid-{uuid4()}"))
    SqlAlchemyTenantRepositoryAdapter(database).add(tenant)
    return tenant.id


def test_a_cutoff_is_declared_replaced_and_withdrawn(database: Engine) -> None:
    cutoffs = SqlAlchemyModelCutoffRepositoryAdapter(database, new_tenant(database))
    cutoffs.declare("modello", date(2026, 3, 1))
    cutoffs.declare("altro", date(2025, 1, 31))

    cutoffs.declare("modello", date(2026, 4, 1))
    assert cutoffs.declared() == {"modello": date(2026, 4, 1), "altro": date(2025, 1, 31)}

    cutoffs.withdraw("modello")
    cutoffs.withdraw("mai dichiarato")
    assert cutoffs.declared() == {"altro": date(2025, 1, 31)}


def test_a_tenant_sees_and_withdraws_only_its_own(database: Engine) -> None:
    mine = SqlAlchemyModelCutoffRepositoryAdapter(database, new_tenant(database))
    other = SqlAlchemyModelCutoffRepositoryAdapter(database, new_tenant(database))
    mine.declare("modello", date(2026, 3, 1))

    assert other.declared() == {}
    other.withdraw("modello")

    assert mine.declared() == {"modello": date(2026, 3, 1)}
