"""ADR ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti: an order waiting before the closing of a reversal
carried its opening reads back with none after the migration, which a repeated release applies again.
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
from autotrading.domain.orders.flow_order import FlowOpening
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.order import OrderOrigin, OrderSource
from autotrading.domain.orders.protection_request import ProtectionRequest
from autotrading.domain.orders.waiting_order import WaitingOrder
from autotrading.domain.tenancy.tenant import Tenant
from autotrading.domain.tenancy.user_id import UserId
from tests.support.accounts import an_account
from tests.support.postgres import database_migrated_to

pytestmark = pytest.mark.integration

BEFORE_THE_FOLLOWING_OPENING = "0065"
EXPIRES_AT = datetime(2026, 12, 11, 14, 15, tzinfo=UTC)


def test_an_order_waiting_before_reads_back_with_no_opening_to_follow_and_takes_one_after(tmp_path: Path) -> None:
    with database_migrated_to(tmp_path, BEFORE_THE_FOLLOWING_OPENING) as (database, migrate_the_rest):
        tenant = Tenant.found_for(UserId(f"oid-{uuid4()}"))
        SqlAlchemyTenantRepositoryAdapter(database).add(tenant)
        account = an_account(tenant.id, "conto", SealedCredentials(1, b"\x00sealed"))
        SqlAlchemyAccountRepositoryAdapter(database, tenant.id).add(account)

        migrate_the_rest(again_from=BEFORE_THE_FOLLOWING_OPENING)

        waiting = SqlAlchemyWaitingOrderRepositoryAdapter(database, tenant.id)
        limit = LimitOrder("BTC", Direction.LONG, Decimal("0.002"), Decimal(90010), reduce_only=True)
        closing = WaitingOrder(account.id.value, OrderSource(OrderOrigin.MANUAL, "oid-anna"), 2, limit, EXPIRES_AT)
        waiting.add(closing)
        assert waiting.of_account(account.id.value) == (closing,)
        opening = FlowOpening("BTC", Direction.SHORT, Decimal(180), 3, ProtectionRequest(None, None, Decimal(10), None))
        waiting.follow_with(closing.id, opening)
        assert waiting.of_account(account.id.value) == (closing.followed_by(opening),)
