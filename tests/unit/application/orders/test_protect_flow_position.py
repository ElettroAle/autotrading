"""The protections of a position a flow just opened (R3.1.2), here of a flow without a default stop loss (R5.5.10)."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from autotrading.application.orders.protect_flow_position import (
    ProtectFlowPositionCommand,
    ProtectFlowPositionUseCase,
)
from autotrading.application.orders.sending import RetriedCalls
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.flow_link import FlowLink
from autotrading.domain.orders.flow_order import FlowOpening
from autotrading.domain.orders.order import OrderOrigin, OrderSource
from autotrading.domain.orders.protection_kind import ProtectionKind
from autotrading.domain.orders.protection_request import ProtectionRequest
from autotrading.domain.orders.slippage import Slippage
from tests.fakes.order_exchange import FakeOrderExchangeAdapter
from tests.fakes.order_repository import InMemoryOrderRepositoryAdapter
from tests.fakes.pause import FakePauseAdapter
from tests.fakes.protection_exchange import FakeProtectionExchangeAdapter
from tests.fakes.protection_repository import InMemoryProtectionRepositoryAdapter, ProtectionStore
from tests.fakes.trading_access import TENANT
from tests.support.exchange_connections import connection_of
from tests.support.retries import unlimited_retry
from tests.support.shared_assets import alignment, no_shared_assets
from tests.support.trading import HYPERLIQUID, new_access

ENTRY_PRICE = Decimal(60000)


def test_without_a_default_stop_the_position_stays_open_with_its_take_profit_alone() -> None:
    exchange, protections = FakeOrderExchangeAdapter(), FakeProtectionExchangeAdapter()
    orders = InMemoryOrderRepositoryAdapter()
    exchanges = {HYPERLIQUID: connection_of(exchange, protections)}
    recorded = InMemoryProtectionRepositoryAdapter(ProtectionStore(), TENANT)
    use_case = ProtectFlowPositionUseCase(
        exchanges, recorded, orders, Slippage.default(), no_shared_assets(), alignment(exchanges, recorded)
    )
    flow_id, planned_at = uuid4(), datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
    opening = FlowOpening(
        "BTC", Direction.LONG, Decimal(200), 2, ProtectionRequest(None, None, Decimal(0), Decimal(10))
    )
    source = OrderSource(OrderOrigin.FLOW, flow=FlowLink(flow_id, planned_at, "BTC"))
    calls = RetriedCalls(unlimited_retry(FakePauseAdapter()))

    outcome = use_case.execute(
        ProtectFlowPositionCommand(
            new_access(), uuid4(), flow_id, source, opening, ENTRY_PRICE, exchange.market("BTC"), calls
        )
    )

    assert (outcome.closing, outcome.notes, orders.orders) == (None, (), [])
    assert [(order.kind, order.trigger_price) for order in protections.placed] == [
        (ProtectionKind.TAKE_PROFIT, Decimal(66000))
    ]
