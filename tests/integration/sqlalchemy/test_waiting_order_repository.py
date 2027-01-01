"""The orders at limit the platform has waiting on the exchange, on PostgreSQL under row level security (R1.5.6, ADR
ordine-a-limite-in-attesa-registrato-dalla-piattaforma)."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine, func, select

from autotrading.adapters.outbound.sqlalchemy.account_repository import SqlAlchemyAccountRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.flow_repository import SqlAlchemyFlowRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.flow_waiting_orders import SqlAlchemyFlowWaitingOrdersAdapter
from autotrading.adapters.outbound.sqlalchemy.order_repository import SqlAlchemyOrderRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.platform_orders import SqlAlchemyPlatformOrdersAdapter
from autotrading.adapters.outbound.sqlalchemy.tables import orders, waiting_orders
from autotrading.adapters.outbound.sqlalchemy.tenant_repository import SqlAlchemyTenantRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.waiting_order_repository import SqlAlchemyWaitingOrderRepositoryAdapter
from autotrading.application.tenancy.errors import CrossTenantAccessError
from autotrading.domain.accounts.account_id import AccountId
from autotrading.domain.accounts.sealed_credentials import SealedCredentials
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.ledger import PlatformOrder
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.flows.waiting_order import FlowWaitingOrder
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.execution import Execution
from autotrading.domain.orders.flow_link import FlowLink
from autotrading.domain.orders.flow_order import FlowOpening
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.order import Order, OrderOrigin, OrderSource
from autotrading.domain.orders.protection_request import ProtectionRequest
from autotrading.domain.orders.slippage import Slippage
from autotrading.domain.orders.waiting_order import WaitingOrder
from autotrading.domain.tenancy.tenant import Tenant
from autotrading.domain.tenancy.tenant_id import TenantId
from autotrading.domain.tenancy.user_id import UserId
from tests.support.accounts import an_account
from tests.support.flows import a_flow

pytestmark = pytest.mark.integration

PLANNED_AT = datetime(2026, 12, 11, 10, 15, tzinfo=UTC)
EXPIRES_AT = datetime(2026, 12, 11, 14, 15, tzinfo=UTC)
PROTECTION = ProtectionRequest(Decimal("88000.5"), None, Decimal(4), Decimal(9))


def new_flow(database: Engine) -> tuple[TenantId, UUID, FlowId]:
    tenant = Tenant.found_for(UserId(f"oid-{uuid4()}"))
    SqlAlchemyTenantRepositoryAdapter(database).add(tenant)
    account = an_account(tenant.id, f"conto-{uuid4()}", SealedCredentials(1, b"\x00sealed"))
    SqlAlchemyAccountRepositoryAdapter(database, tenant.id).add(account)
    flow = a_flow(tenant.id, name=f"flusso-{uuid4()}", account_id=account.id.value)
    SqlAlchemyFlowRepositoryAdapter(database, tenant.id).add(flow)
    return tenant.id, account.id.value, flow.id


def an_opening(account_id: UUID, flow_id: FlowId, coin: str = "BTC") -> WaitingOrder:
    source = OrderSource(OrderOrigin.FLOW, flow=FlowLink(flow_id.value, PLANNED_AT, coin))
    order = LimitOrder(coin, Direction.LONG, Decimal("0.00222"), Decimal("90000.5"))
    return WaitingOrder(account_id, source, 2, order, EXPIRES_AT, PROTECTION)


def test_a_waiting_order_reads_back_whole_by_account_and_by_flow(database: Engine) -> None:
    tenant_id, account_id, flow_id = new_flow(database)
    waiting = SqlAlchemyWaitingOrderRepositoryAdapter(database, tenant_id)
    order = an_opening(account_id, flow_id)

    waiting.add(order)

    assert waiting.of_account(account_id) == (order,)
    assert waiting.waiting_of_flow(flow_id.value) == (order,)
    assert waiting.of_account(uuid4()) == ()
    assert waiting.waiting_of_flow(uuid4()) == ()


def test_an_order_of_a_user_without_a_flow_reads_back_whole(database: Engine) -> None:
    tenant_id, account_id, _ = new_flow(database)
    waiting = SqlAlchemyWaitingOrderRepositoryAdapter(database, tenant_id)
    limit = LimitOrder("ETH", Direction.SHORT, Decimal("0.5"), Decimal(3000), reduce_only=True)
    order = WaitingOrder(account_id, OrderSource(OrderOrigin.MANUAL, "oid-anna"), 3, limit, EXPIRES_AT)

    waiting.add(order)

    assert waiting.of_account(account_id) == (order,)


def test_the_orders_read_back_the_first_sent_first(database: Engine) -> None:
    tenant_id, account_id, flow_id = new_flow(database)
    waiting = SqlAlchemyWaitingOrderRepositoryAdapter(database, tenant_id)
    first, second = an_opening(account_id, flow_id), an_opening(account_id, flow_id, "ETH")

    waiting.add(first)
    waiting.add(second)

    assert waiting.of_account(account_id) == (first, second)


def test_an_account_has_waiting_orders_only_while_an_order_of_it_waits(database: Engine) -> None:
    tenant_id, account_id, flow_id = new_flow(database)
    waiting = SqlAlchemyWaitingOrderRepositoryAdapter(database, tenant_id)
    assert not waiting.has_waiting_orders(AccountId(account_id))

    waiting.add(an_opening(account_id, flow_id))

    assert waiting.has_waiting_orders(AccountId(account_id))
    assert not waiting.has_waiting_orders(AccountId(uuid4()))


def test_what_the_exchange_executed_so_far_is_recorded_on_the_order(database: Engine) -> None:
    tenant_id, account_id, flow_id = new_flow(database)
    waiting = SqlAlchemyWaitingOrderRepositoryAdapter(database, tenant_id)
    order, other = an_opening(account_id, flow_id), an_opening(account_id, flow_id, "ETH")
    waiting.add(order)
    waiting.add(other)

    waiting.record_filled(order.id, Decimal("0.001"))

    assert waiting.of_account(account_id) == (order.filled(Decimal("0.001")), other)


def test_a_removed_order_no_longer_waits(database: Engine) -> None:
    tenant_id, account_id, flow_id = new_flow(database)
    waiting = SqlAlchemyWaitingOrderRepositoryAdapter(database, tenant_id)
    order, other = an_opening(account_id, flow_id), an_opening(account_id, flow_id, "ETH")
    waiting.add(order)
    waiting.add(other)

    waiting.remove(order.id)

    assert waiting.of_account(account_id) == (other,)


def test_the_orders_of_a_tenant_are_invisible_and_untouchable_for_another(database: Engine) -> None:
    tenant_id, account_id, flow_id = new_flow(database)
    other_tenant, _, _ = new_flow(database)
    order = an_opening(account_id, flow_id)
    SqlAlchemyWaitingOrderRepositoryAdapter(database, tenant_id).add(order)
    intruder = SqlAlchemyWaitingOrderRepositoryAdapter(database, other_tenant)

    intruder.record_filled(order.id, Decimal("0.001"))
    intruder.remove(order.id)

    assert intruder.of_account(account_id) == ()
    assert intruder.waiting_of_flow(flow_id.value) == ()
    assert SqlAlchemyFlowWaitingOrdersAdapter(database, other_tenant).waiting_of(flow_id) == ()
    assert SqlAlchemyWaitingOrderRepositoryAdapter(database, tenant_id).of_account(account_id) == (order,)


def test_without_a_tenant_no_waiting_order_is_visible(database: Engine) -> None:
    tenant_id, account_id, flow_id = new_flow(database)
    SqlAlchemyWaitingOrderRepositoryAdapter(database, tenant_id).add(an_opening(account_id, flow_id))

    # A query written without any tenant filter: only row level security stands between tenants.
    with database.begin() as connection:
        assert connection.execute(select(waiting_orders)).all() == []


def test_an_order_on_the_account_of_another_tenant_cannot_be_written(database: Engine) -> None:
    tenant_id, _, _ = new_flow(database)
    _, other_account, other_flow = new_flow(database)

    with pytest.raises(CrossTenantAccessError):
        SqlAlchemyWaitingOrderRepositoryAdapter(database, tenant_id).add(an_opening(other_account, other_flow))


def test_the_flow_reads_its_waiting_orders_with_what_was_executed(database: Engine) -> None:
    tenant_id, account_id, flow_id = new_flow(database)
    waiting = SqlAlchemyWaitingOrderRepositoryAdapter(database, tenant_id)
    order = an_opening(account_id, flow_id)
    waiting.add(order)
    waiting.record_filled(order.id, Decimal("0.001"))

    read = SqlAlchemyFlowWaitingOrdersAdapter(database, tenant_id).waiting_of(flow_id)

    assert read == (
        FlowWaitingOrder(
            "BTC", TradeSide.LONG, True, Decimal("90000.5"), Decimal("0.00222"), Decimal("0.001"), 2, EXPIRES_AT
        ),
    )
    assert SqlAlchemyFlowWaitingOrdersAdapter(database, tenant_id).waiting_of(FlowId(uuid4())) == ()


def test_a_waiting_order_is_known_to_the_platform_with_its_flow_from_the_moment_it_is_sent(database: Engine) -> None:
    tenant_id, account_id, flow_id = new_flow(database)
    order = an_opening(account_id, flow_id)
    SqlAlchemyWaitingOrderRepositoryAdapter(database, tenant_id).add(order)

    known = SqlAlchemyPlatformOrdersAdapter(database, tenant_id).orders_among(account_id, [order.id.value, uuid4()])

    assert known == {order.id.value: PlatformOrder(flow_id, leverage=order.leverage)}
    assert SqlAlchemyPlatformOrdersAdapter(database, tenant_id).orders_among(uuid4(), [order.id.value]) == {}


def test_a_concluded_order_is_recorded_with_the_price_it_waited_at(database: Engine) -> None:
    tenant_id, account_id, flow_id = new_flow(database)
    waiting = an_opening(account_id, flow_id)
    execution = Execution(Decimal("0.00222"), Decimal("90000.5"), Decimal("0.03"), Decimal(0), PLANNED_AT)
    concluded = Order.executed(waiting.request(Slippage.percent(Decimal(5))), execution)

    SqlAlchemyOrderRepositoryAdapter(database, tenant_id).add(concluded)

    with database.begin() as connection:
        connection.execute(select(func.set_config("app.tenant_id", str(tenant_id.value), True)))
        prices = connection.execute(select(orders.c.limit_price)).scalars().all()
    assert prices == [Decimal("90000.5")]


def test_the_closing_of_a_reversal_carries_the_opening_that_follows_it(database: Engine) -> None:
    """ADR-ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti."""
    tenant_id, account_id, flow_id = new_flow(database)
    waiting = SqlAlchemyWaitingOrderRepositoryAdapter(database, tenant_id)
    source = OrderSource(OrderOrigin.FLOW, flow=FlowLink(flow_id.value, PLANNED_AT, "BTC"))
    limit = LimitOrder("BTC", Direction.LONG, Decimal("0.002"), Decimal(90010), reduce_only=True)
    closing = WaitingOrder(account_id, source, 2, limit, EXPIRES_AT)
    waiting.add(closing)
    opening = FlowOpening("BTC", Direction.SHORT, Decimal("180.5"), 3, PROTECTION)

    waiting.follow_with(closing.id, opening)

    assert waiting.waiting_of_flow(flow_id.value) == (closing.followed_by(opening),)


def test_a_closing_of_a_part_reads_back_as_closing_a_part(database: Engine) -> None:
    """ADR-chiusura-parziale-a-limite-seguita-per-la-sola-parte (Bug 869)."""
    tenant_id, account_id, flow_id = new_flow(database)
    waiting = SqlAlchemyWaitingOrderRepositoryAdapter(database, tenant_id)
    source = OrderSource(OrderOrigin.FLOW, flow=FlowLink(flow_id.value, PLANNED_AT, "BTC"))
    limit = LimitOrder("BTC", Direction.LONG, Decimal("0.002"), Decimal(90010), reduce_only=True)
    part, whole = (
        WaitingOrder(account_id, source, 2, limit, EXPIRES_AT, closes_part=True),
        an_opening(account_id, flow_id),
    )

    waiting.add(part)
    waiting.add(whole)

    assert waiting.waiting_of_flow(flow_id.value) == (part, whole)
    assert [order.closes_part for order in waiting.of_account(account_id)] == [True, False]


def test_the_opening_that_follows_is_untouchable_for_another_tenant(database: Engine) -> None:
    tenant_id, account_id, flow_id = new_flow(database)
    other_tenant, _, _ = new_flow(database)
    source = OrderSource(OrderOrigin.FLOW, flow=FlowLink(flow_id.value, PLANNED_AT, "BTC"))
    limit = LimitOrder("BTC", Direction.LONG, Decimal("0.002"), Decimal(90010), reduce_only=True)
    closing = WaitingOrder(account_id, source, 2, limit, EXPIRES_AT)
    owner = SqlAlchemyWaitingOrderRepositoryAdapter(database, tenant_id)
    owner.add(closing)

    SqlAlchemyWaitingOrderRepositoryAdapter(database, other_tenant).follow_with(
        closing.id, FlowOpening("BTC", Direction.SHORT, Decimal(180), 3, PROTECTION)
    )

    assert owner.waiting_of_flow(flow_id.value) == (closing,)


def test_the_name_of_a_flow_is_read_only_by_its_tenant(database: Engine) -> None:
    tenant_id, _, flow_id = new_flow(database)
    other_tenant, _, _ = new_flow(database)
    name = SqlAlchemyFlowRepositoryAdapter(database, tenant_id).get(flow_id).name.value

    assert SqlAlchemyWaitingOrderRepositoryAdapter(database, tenant_id).flow_name(flow_id.value) == name
    assert SqlAlchemyWaitingOrderRepositoryAdapter(database, other_tenant).flow_name(flow_id.value) is None
    assert SqlAlchemyWaitingOrderRepositoryAdapter(database, tenant_id).flow_name(uuid4()) is None
