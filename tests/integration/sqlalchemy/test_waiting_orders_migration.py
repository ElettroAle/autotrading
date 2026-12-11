"""ADR ordine-a-limite-in-attesa-registrato-dalla-piattaforma: the orders recorded before the orders at limit existed
went at the market price and read without a limit price after the migration, which a repeated release applies again.
"""

from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from autotrading.adapters.outbound.sqlalchemy.account_repository import SqlAlchemyAccountRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.order_repository import SqlAlchemyOrderRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.tables import orders
from autotrading.adapters.outbound.sqlalchemy.tenant_repository import SqlAlchemyTenantRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.waiting_order_repository import SqlAlchemyWaitingOrderRepositoryAdapter
from autotrading.domain.accounts.sealed_credentials import SealedCredentials
from autotrading.domain.tenancy.tenant import Tenant
from autotrading.domain.tenancy.user_id import UserId
from tests.support.accounts import an_account
from tests.support.orders import an_executed_order
from tests.support.postgres import database_migrated_to

pytestmark = pytest.mark.integration

BEFORE_THE_WAITING_ORDERS = "0064"


def test_an_order_recorded_before_the_orders_at_limit_reads_without_a_limit_price(tmp_path: Path) -> None:
    with database_migrated_to(tmp_path, BEFORE_THE_WAITING_ORDERS) as (database, migrate_the_rest):
        tenant = Tenant.found_for(UserId(f"oid-{uuid4()}"))
        SqlAlchemyTenantRepositoryAdapter(database).add(tenant)
        account = an_account(tenant.id, "conto", SealedCredentials(1, b"\x00sealed"))
        SqlAlchemyAccountRepositoryAdapter(database, tenant.id).add(account)
        SqlAlchemyOrderRepositoryAdapter(database, tenant.id).add(an_executed_order(account.id.value))

        migrate_the_rest(again_from=BEFORE_THE_WAITING_ORDERS)

        with database.begin() as connection:
            connection.execute(select(func.set_config("app.tenant_id", str(tenant.id.value), True)))
            prices = connection.execute(select(orders.c.limit_price)).scalars().all()
        assert prices == [None]
        assert SqlAlchemyWaitingOrderRepositoryAdapter(database, tenant.id).of_account(account.id.value) == ()
