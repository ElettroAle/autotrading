"""ADR esecuzione-a-limite-nella-configurazione-del-flusso: the versions saved before the execution existed read at
market without a wait after the migration, in the columns of their row and without a new version.
"""

from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from autotrading.adapters.outbound.sqlalchemy.account_repository import SqlAlchemyAccountRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.flow_repository import SqlAlchemyFlowRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.tables import flow_versions
from autotrading.adapters.outbound.sqlalchemy.tenant_repository import SqlAlchemyTenantRepositoryAdapter
from autotrading.domain.accounts.sealed_credentials import SealedCredentials
from autotrading.domain.flows.execution_mode import ExecutionMode
from autotrading.domain.tenancy.tenant import Tenant
from autotrading.domain.tenancy.user_id import UserId
from tests.support.accounts import an_account
from tests.support.flows import a_flow
from tests.support.postgres import database_migrated_to

pytestmark = pytest.mark.integration

BEFORE_THE_EXECUTION = "0063"


def test_a_version_saved_before_the_execution_reads_at_market_without_a_wait(tmp_path: Path) -> None:
    with database_migrated_to(tmp_path, BEFORE_THE_EXECUTION) as (database, migrate_the_rest):
        tenant = Tenant.found_for(UserId(f"oid-{uuid4()}"))
        SqlAlchemyTenantRepositoryAdapter(database).add(tenant)
        account = an_account(tenant.id, "conto", SealedCredentials(1, b"\x00sealed"))
        SqlAlchemyAccountRepositoryAdapter(database, tenant.id).add(account)
        flows = SqlAlchemyFlowRepositoryAdapter(database, tenant.id)
        flow = a_flow(tenant.id, account_id=account.id.value)
        flows.add(flow)

        migrate_the_rest()

        configuration = flows.get(flow.id).configuration
        assert (configuration.execution, configuration.limit_wait_minutes) == (ExecutionMode.MARKET, None)
        assert flows.version(flow.id, 1) == flow.configuration
        with database.begin() as connection:
            connection.execute(select(func.set_config("app.tenant_id", str(tenant.id.value), True)))
            saved = connection.execute(select(flow_versions.c.execution, flow_versions.c.limit_wait_minutes)).all()
        assert [tuple(row) for row in saved] == [("market", None)]
