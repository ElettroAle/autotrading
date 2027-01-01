"""R7.2.4: the positions of a flow on the assets that left its automatic universe close in the cycle, at the market
price, and enter the history with the reason of the universe."""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from autotrading.application.orders.cancel_protections import CancelProtectionsUseCase
from autotrading.application.orders.close_universe_exits import CloseUniverseExitsUseCase
from autotrading.application.orders.execute_flow_orders import ExecuteFlowOrdersUseCase, FlowOrderProtection
from autotrading.application.orders.follow_flow_orders import FlowOrderFollowers, FollowFlowOrdersUseCase
from autotrading.application.orders.place_waiting_order import PlaceWaitingOrderUseCase
from autotrading.application.orders.protect_flow_position import ProtectFlowPositionUseCase
from autotrading.application.orders.update_flow_protection import UpdateFlowProtectionUseCase
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.flow_link import FlowLink
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.slippage import Slippage
from tests.fakes.cycles import FakeClockAdapter
from tests.fakes.flow_closing_recorder import FakeFlowClosingRecorderAdapter
from tests.fakes.order_exchange import FakeOrderExchangeAdapter
from tests.fakes.order_repository import InMemoryOrderRepositoryAdapter
from tests.fakes.pause import FakePauseAdapter
from tests.fakes.protection_exchange import FakeProtectionExchangeAdapter
from tests.fakes.protection_repository import InMemoryProtectionRepositoryAdapter, ProtectionStore
from tests.fakes.trading_access import TENANT, FakeTradingAccessAdapter
from tests.fakes.waiting_orders import InMemoryWaitingOrderRepositoryAdapter, WaitingOrderStore
from tests.support.exchange_connections import connection_of
from tests.support.retries import unlimited_retry
from tests.support.shared_assets import alignment, no_shared_assets
from tests.support.trading import HYPERLIQUID, new_access

FLOW_ID = uuid4()
CYCLE = datetime(2025, 12, 22, tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class Exits:
    account_id: UUID
    flow_id: UUID
    flow_name: str
    cycle: datetime
    assets: tuple[str, ...]


class Silent:
    def execute(self, *_: object, **__: object) -> None:
        raise AssertionError


def test_closes_the_positions_of_the_assets_that_left_and_records_them_with_their_reason() -> None:
    accesses, exchange = FakeTradingAccessAdapter(), FakeOrderExchangeAdapter()
    orders = InMemoryOrderRepositoryAdapter()
    account_id = uuid4()
    accesses.accesses[account_id] = new_access()
    exchange.hold(accesses.accesses[account_id], HeldPosition("ETH", Direction.LONG, Decimal("0.5"), 2, Decimal(100)))
    protections = InMemoryProtectionRepositoryAdapter(ProtectionStore(), TENANT)
    exchanges = {HYPERLIQUID: connection_of(exchange, FakeProtectionExchangeAdapter())}
    slippage = Slippage.default()
    execute = ExecuteFlowOrdersUseCase(
        accesses.use_case,
        exchanges,
        orders,
        slippage,
        FlowOrderProtection(
            ProtectFlowPositionUseCase(
                exchanges, protections, orders, slippage, no_shared_assets(), alignment(exchanges, protections)
            ),
            CancelProtectionsUseCase(accesses.use_case, exchanges, protections),
            UpdateFlowProtectionUseCase(exchanges, protections, no_shared_assets(), alignment(exchanges, protections)),
            alignment(exchanges, protections),
        ),
        unlimited_retry(FakePauseAdapter()),
        PlaceWaitingOrderUseCase(
            exchanges,
            InMemoryWaitingOrderRepositoryAdapter(WaitingOrderStore(), TENANT),
            orders,
            slippage,
            FakeClockAdapter(CYCLE),
        ),
        no_shared_assets(),
    )
    recorder = FakeFlowClosingRecorderAdapter()
    follow = FollowFlowOrdersUseCase(FlowOrderFollowers(Silent(), Silent(), recorder))

    sent = CloseUniverseExitsUseCase(execute, follow).execute(Exits(account_id, FLOW_ID, "beta", CYCLE, ("ETH", "OP")))

    [closing] = sent
    assert closing.request.market_order.coin == "ETH"
    assert closing.request.market_order.reduce_only
    assert closing.request.source.flow == FlowLink(FLOW_ID, CYCLE, "ETH")
    assert orders.orders == [closing]
    [recorded] = recorder.closings
    assert (recorded.flow_id, recorded.cycle, recorded.asset) == (FLOW_ID, CYCLE, "ETH")
    assert recorded.universe_exit
    assert not recorded.reversing
