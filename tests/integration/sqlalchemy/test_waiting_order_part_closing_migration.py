"""ADR chiusura-parziale-a-limite-seguita-per-la-sola-parte (Bug 869): an order waiting before the migration reads back
as a closing of the whole position, and a closing of a part saved after reads back as such, also when a repeated
release applies the migration again.
"""

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest

from autotrading.adapters.outbound.sqlalchemy.account_repository import SqlAlchemyAccountRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.tenant_repository import SqlAlchemyTenantRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.waiting_order_repository import SqlAlchemyWaitingOrderRepositoryAdapter
from autotrading.domain.accounts.sealed_credentials import SealedCredentials
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.order import OrderOrigin, OrderSource
from autotrading.domain.orders.waiting_order import WaitingOrder
from autotrading.domain.tenancy.tenant import Tenant
from autotrading.domain.tenancy.user_id import UserId
from tests.support.accounts import an_account
from tests.support.postgres import database_migrated_to

pytestmark = pytest.mark.integration

BEFORE_THE_PART_CLOSING = "0071"
EXPIRES_AT = datetime(2026, 12, 28, 14, 15, tzinfo=UTC)
SOURCE = OrderSource(OrderOrigin.MANUAL, "oid-anna")


def test_an_order_waiting_before_reads_back_closing_the_whole_position_and_a_part_after(tmp_path: Path) -> None:
    with database_migrated_to(tmp_path, BEFORE_THE_PART_CLOSING) as (database, migrate_the_rest):
        tenant = Tenant.found_for(UserId(f"oid-{uuid4()}"))
        SqlAlchemyTenantRepositoryAdapter(database).add(tenant)
        account = an_account(tenant.id, "conto", SealedCredentials(1, b"\x00sealed"))
        SqlAlchemyAccountRepositoryAdapter(database, tenant.id).add(account)
        waiting = SqlAlchemyWaitingOrderRepositoryAdapter(database, tenant.id)
        limit = LimitOrder("BTC", Direction.LONG, Decimal("0.002"), Decimal(90010), reduce_only=True)
        before = WaitingOrder(account.id.value, SOURCE, 2, limit, EXPIRES_AT, closes_part=True)
        waiting.add(before)

        migrate_the_rest(again_from=BEFORE_THE_PART_CLOSING)

        part = WaitingOrder(
            account.id.value,
            SOURCE,
            2,
            LimitOrder("ETH", Direction.LONG, Decimal(1), Decimal(4000), reduce_only=True),
            EXPIRES_AT,
            closes_part=True,
        )
        waiting.add(part)
        assert [order.closes_part for order in waiting.of_account(account.id.value)] == [False, True]
