"""The rows of the orders at limit waiting on the exchange, as the adapters write and read them (R1.5.6, ADR
ordine-a-limite-in-attesa-registrato-dalla-piattaforma). The queries and the row level security are proven by the
integration tests of the same adapters.
"""

from datetime import UTC, datetime
from decimal import Decimal
from typing import cast
from uuid import uuid4

import pytest

from autotrading.adapters.outbound.sqlalchemy.flow_waiting_orders import flow_waiting_order_of
from autotrading.adapters.outbound.sqlalchemy.platform_orders import waiting_platform_orders
from autotrading.adapters.outbound.sqlalchemy.waiting_order_repository import (
    _WaitingOrderRow,
    following_columns,
    row_of,
    waiting_order_of,
)
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.ledger import PlatformOrder
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.flows.waiting_order import FlowWaitingOrder
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.flow_link import FlowLink
from autotrading.domain.orders.flow_order import FlowOpening
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.order import OrderOrigin, OrderSource
from autotrading.domain.orders.protection_request import ProtectionRequest
from autotrading.domain.orders.waiting_order import WaitingOrder
from autotrading.domain.tenancy.tenant_id import TenantId

PLANNED_AT = datetime(2026, 12, 11, 10, 15, tzinfo=UTC)
EXPIRES_AT = datetime(2026, 12, 11, 14, 15, tzinfo=UTC)
FLOW_ID = uuid4()
OF_A_CYCLE = OrderSource(OrderOrigin.FLOW, flow=FlowLink(FLOW_ID, PLANNED_AT, "BTC"))
PROTECTION = ProtectionRequest(Decimal(88000), None, Decimal(4), Decimal(9))


def an_opening(source: OrderSource = OF_A_CYCLE, protection: ProtectionRequest | None = PROTECTION) -> WaitingOrder:
    order = LimitOrder("BTC", Direction.LONG, Decimal("0.00222"), Decimal(90000))
    return WaitingOrder(uuid4(), source, 2, order, EXPIRES_AT, protection, Decimal("0.001"))


def read_back(order: WaitingOrder, tenant_id: TenantId) -> _WaitingOrderRow:
    return cast("_WaitingOrderRow", row_of(order, tenant_id))


def test_an_opening_of_a_cycle_is_saved_with_who_sent_it_and_what_the_exchange_does_not_keep() -> None:
    tenant_id, order = TenantId.new(), an_opening()

    assert row_of(order, tenant_id) == {
        "id": order.id.value,
        "tenant_id": tenant_id.value,
        "account_id": order.account_id,
        "origin": "FLOW",
        "user_id": None,
        "flow_id": FLOW_ID,
        "cycle_planned_at": PLANNED_AT,
        "decision_asset": "BTC",
        "coin": "BTC",
        "direction": "long",
        "reduce_only": False,
        "leverage": 2,
        "size": Decimal("0.00222"),
        "price": Decimal(90000),
        "filled_size": Decimal("0.001"),
        "expires_at": EXPIRES_AT,
        "protection_stop": Decimal(88000),
        "protection_target": None,
        "default_stop_percent": Decimal(4),
        "default_take_profit_percent": Decimal(9),
        "following_value": None,
        "following_leverage": None,
        "closes_part": False,
        "quota_entry_price": None,
    }


@pytest.mark.parametrize(
    "order",
    [
        an_opening(),
        an_opening(protection=None),
        an_opening(OrderSource(OrderOrigin.MANUAL, "oid-anna"), None),
        an_opening(OrderSource(OrderOrigin.MANUAL, "oid-anna", closing_flow_id=FLOW_ID), None),
    ],
    ids=["of a cycle", "without protection", "of a user", "closing of a flow"],
)
def test_a_saved_order_reads_back_whole(order: WaitingOrder) -> None:
    assert waiting_order_of(read_back(order, TenantId.new())) == order


def test_a_closing_reads_back_as_one_that_only_reduces_the_position() -> None:
    limit = LimitOrder("ETH", Direction.LONG, Decimal("0.5"), Decimal(3000), reduce_only=True)
    closing = WaitingOrder(uuid4(), OF_A_CYCLE, 3, limit, EXPIRES_AT)

    assert waiting_order_of(read_back(closing, TenantId.new())) == closing
    assert not waiting_order_of(read_back(closing, TenantId.new())).is_opening


def test_a_closing_of_a_part_is_saved_and_reads_back_as_closing_a_part() -> None:
    """ADR-chiusura-parziale-a-limite-seguita-per-la-sola-parte (Bug 869)."""
    limit = LimitOrder("ETH", Direction.LONG, Decimal("0.2"), Decimal(3000), reduce_only=True)
    part = WaitingOrder(uuid4(), OF_A_CYCLE, 3, limit, EXPIRES_AT, closes_part=True)

    row = read_back(part, TenantId.new())

    assert row["closes_part"]
    assert waiting_order_of(row) == part


def a_reversing_closing() -> WaitingOrder:
    limit = LimitOrder("BTC", Direction.LONG, Decimal("0.5"), Decimal(90010), reduce_only=True)
    following = FlowOpening("BTC", Direction.SHORT, Decimal(180), 3, PROTECTION)
    return WaitingOrder(uuid4(), OF_A_CYCLE, 2, limit, EXPIRES_AT, following=following)


def test_the_closing_of_a_reversal_is_saved_with_the_opening_that_follows_it() -> None:
    """ADR-ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti: the closing carries the opening to send after."""
    row = row_of(a_reversing_closing(), TenantId.new())

    assert (row["following_value"], row["following_leverage"]) == (Decimal(180), 3)
    assert (row["protection_stop"], row["default_stop_percent"]) == (Decimal(88000), Decimal(4))


def test_the_closing_of_a_reversal_reads_back_with_its_opening_on_the_opposite_side() -> None:
    closing = a_reversing_closing()

    read = waiting_order_of(read_back(closing, TenantId.new()))

    assert read == closing
    assert read.protection is None
    assert read.following is not None
    assert read.following.direction is Direction.SHORT


def test_the_columns_of_the_opening_that_follows_are_those_an_update_writes() -> None:
    following = FlowOpening("BTC", Direction.SHORT, Decimal(180), 3, PROTECTION)

    assert following_columns(following) == {
        "following_value": Decimal(180),
        "following_leverage": 3,
        "protection_stop": Decimal(88000),
        "protection_target": None,
        "default_stop_percent": Decimal(4),
        "default_take_profit_percent": Decimal(9),
    }
    assert following_columns(None) == {"following_value": None, "following_leverage": None}


def test_the_flow_reads_a_waiting_order_with_side_kind_price_sizes_and_expiry() -> None:
    row = read_back(an_opening(), TenantId.new())

    assert flow_waiting_order_of(row) == FlowWaitingOrder(
        "BTC", TradeSide.LONG, True, Decimal(90000), Decimal("0.00222"), Decimal("0.001"), 2, EXPIRES_AT
    )


def test_the_flow_reads_a_closing_as_not_an_opening() -> None:
    limit = LimitOrder("BTC", Direction.SHORT, Decimal("0.5"), Decimal(3000), reduce_only=True)
    row = read_back(WaitingOrder(uuid4(), OF_A_CYCLE, 3, limit, EXPIRES_AT), TenantId.new())

    read = flow_waiting_order_of(row)

    assert (read.side, read.opening) == (TradeSide.SHORT, False)


def test_a_waiting_order_is_a_platform_order_with_its_flow() -> None:
    of_flow, of_user = uuid4(), uuid4()

    assert waiting_platform_orders([(of_flow, FLOW_ID, 3), (of_user, None, 2)]) == {
        of_flow: PlatformOrder(FlowId(FLOW_ID), leverage=3),
        of_user: PlatformOrder(None, leverage=2),
    }


def test_the_closing_of_a_quota_reads_back_whole_with_the_opening_on_the_side_it_goes_to() -> None:
    """A closing of a quota is sent on the side of the reversal that follows it (R1.1.10)."""
    limit = LimitOrder("BTC", Direction.SHORT, Decimal("0.5"), Decimal(90010), quota_entry_price=Decimal(88000))
    following = FlowOpening("BTC", Direction.SHORT, Decimal(180), 3, PROTECTION)
    closing = WaitingOrder(uuid4(), OF_A_CYCLE, 2, limit, EXPIRES_AT, following=following)

    row = read_back(closing, TenantId.new())

    assert row["quota_entry_price"] == Decimal(88000)
    assert waiting_order_of(row) == closing
