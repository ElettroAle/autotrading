"""The orders of a flow on an asset other flows of its account have (R1.1.10, ADR
aperture-e-chiusure-di-un-flusso-sulla-sua-quota): the closing takes its quota, the opening takes the lowest leverage,
one flow at a time sends its order and only the protections of the closing flow leave the exchange.
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from autotrading.application.flows.close_offset_quotas import OffsetQuotasClosing
from autotrading.application.orders.cancel_protections import CancelProtectionsCommand, CancelProtectionsUseCase
from autotrading.application.orders.close_exchange_position import (
    CloseExchangePositionCommand,
    CloseExchangePositionUseCase,
    OffsetClosing,
)
from autotrading.application.orders.errors import NoOpenPositionError
from autotrading.application.orders.execute_flow_orders import (
    ExecuteFlowOrdersCommand,
    ExecuteFlowOrdersUseCase,
    FlowOrderProtection,
)
from autotrading.application.orders.follow_flow_orders import FlowOrderFollowers
from autotrading.application.orders.follow_waiting_orders import FollowWaitingOrdersCommand
from autotrading.application.orders.place_waiting_order import PlaceWaitingOrderUseCase
from autotrading.application.orders.protect_flow_position import ProtectFlowPositionUseCase
from autotrading.application.orders.shared_assets import SharedAssets
from autotrading.application.orders.update_flow_protection import UpdateFlowProtectionUseCase
from autotrading.domain.flows.asset_quota import AssetShare, HeldQuota
from autotrading.domain.orders.closing_share import ClosingShare
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.flow_order import FlowClosing, FlowOpening
from autotrading.domain.orders.market_depth import DepthLevel, MarketDepth
from autotrading.domain.orders.order import OrderOrigin, OrderSource
from autotrading.domain.orders.placed_protection import PlacedProtection
from autotrading.domain.orders.protection_kind import ProtectionKind
from autotrading.domain.orders.protection_order import ProtectionOrder
from autotrading.domain.orders.protection_request import ProtectionRequest
from autotrading.domain.orders.slippage import Slippage
from autotrading.domain.orders.waiting_order import WaitingOrder
from tests.fakes.asset_orders_exclusion import InMemoryAssetOrdersExclusionAdapter
from tests.fakes.asset_quotas import FakeAssetQuotasAdapter
from tests.fakes.asset_share import FakeAssetShareAdapter
from tests.fakes.cycles import FakeClockAdapter
from tests.fakes.flow_closing_recorder import FakeFlowClosingRecorderAdapter
from tests.fakes.offset_quotas_closing import FakeOffsetQuotasClosingAdapter
from tests.fakes.order_exchange import FakeOrderExchangeAdapter
from tests.fakes.order_rejected_notices import FakeOrderRejectedNoticeAdapter
from tests.fakes.order_repository import InMemoryOrderRepositoryAdapter
from tests.fakes.pause import FakePauseAdapter
from tests.fakes.position_opened_notices import FakePositionOpenedNoticeAdapter
from tests.fakes.protection_exchange import FakeProtectionExchangeAdapter
from tests.fakes.protection_repository import InMemoryProtectionRepositoryAdapter, ProtectionStore
from tests.fakes.trading_access import TENANT, FakeTradingAccessAdapter
from tests.fakes.waiting_orders import InMemoryWaitingOrderRepositoryAdapter, WaitingOrderStore
from tests.support.closings_of_exchange import ordered
from tests.support.exchange_connections import connection_of
from tests.support.retries import unlimited_retry
from tests.support.shared_assets import alignment
from tests.support.trading import HYPERLIQUID, new_access
from tests.support.waiting_orders import WaitingOrdersWorker

AT = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
SLIPPAGE = Slippage.percent(Decimal(2))
ACCOUNT, ALFA, BETA = uuid4(), uuid4(), uuid4()
NO_PROTECTION = ProtectionRequest(None, None, Decimal(0), None)


class Bench:
    """ETH shared by alfa and beta: alfa has a long quota of 2 entered at 3000, and each flow a stop loss recorded."""

    def __init__(self) -> None:
        self.exchange = FakeOrderExchangeAdapter()
        level = (DepthLevel(Decimal(4000), Decimal(100)),)
        self.exchange.depths["ETH"] = MarketDepth(bids=level, asks=level)
        self.protection_exchange = FakeProtectionExchangeAdapter()
        self.protections = InMemoryProtectionRepositoryAdapter(ProtectionStore(), TENANT)
        self.orders = InMemoryOrderRepositoryAdapter()
        self.accesses = FakeTradingAccessAdapter()
        self.access = new_access()
        self.accesses.accesses[ACCOUNT] = self.access
        self.shares = FakeAssetShareAdapter()
        self.exclusion = InMemoryAssetOrdersExclusionAdapter()
        self.quotas, self.offsets = FakeAssetQuotasAdapter(), FakeOffsetQuotasClosingAdapter()
        self.shared = SharedAssets(self.shares, self.exclusion, self.quotas, self.offsets)
        self.shares.shares[ACCOUNT, ALFA, "ETH"] = AssetShare(Decimal(2), Decimal(3000), 3, 2)
        self.shares.shares[ACCOUNT, BETA, "ETH"] = AssetShare(Decimal(0), Decimal(0), 2, 2)
        exchanges = {HYPERLIQUID: connection_of(self.exchange, self.protection_exchange)}
        self.cancel = CancelProtectionsUseCase(self.accesses.use_case, exchanges, self.protections)
        align = alignment(exchanges, self.protections, self.shared)
        protection = FlowOrderProtection(
            ProtectFlowPositionUseCase(exchanges, self.protections, self.orders, SLIPPAGE, self.shared, align),
            self.cancel,
            UpdateFlowProtectionUseCase(exchanges, self.protections, self.shared, align),
            align,
        )
        self.waiting_store = WaitingOrderStore({ALFA: "alfa"}.get)
        self.waiting = InMemoryWaitingOrderRepositoryAdapter(self.waiting_store, TENANT)
        self.clock = FakeClockAdapter(AT)
        self.execute = ExecuteFlowOrdersUseCase(
            self.accesses.use_case,
            exchanges,
            self.orders,
            SLIPPAGE,
            protection,
            unlimited_retry(FakePauseAdapter()),
            PlaceWaitingOrderUseCase(exchanges, self.waiting, self.orders, SLIPPAGE, self.clock),
            self.shared,
        )
        self.close = CloseExchangePositionUseCase(
            self.accesses.use_case,
            exchanges,
            self.orders,
            SLIPPAGE,
            self.cancel,
            self.shared,
            align,
            unlimited_retry(FakePauseAdapter()),
        )
        self.closings = FakeFlowClosingRecorderAdapter()
        self.follow = WaitingOrdersWorker(
            self.accesses.use_case,
            exchanges,
            self.orders,
            self.protections,
            self.waiting,
            SLIPPAGE,
            self.clock,
            _Unlocked(),
            self.shared,
        ).follow_with(
            FlowOrderFollowers(FakeOrderRejectedNoticeAdapter(), FakePositionOpenedNoticeAdapter(), self.closings)
        )
        for flow_id in (ALFA, BETA):
            self.protections.add(_stop_of(self, flow_id))

    def send(self, flow_id: UUID, *orders: FlowOpening | FlowClosing, wait_minutes: int | None = None) -> None:
        self.execute.execute(ExecuteFlowOrdersCommand(ACCOUNT, flow_id, AT, orders, wait_minutes))

    def protected_flows(self) -> list[UUID]:
        return [protection.flow_id for protection in self.protections.placed(ACCOUNT, "ETH")]

    def waiting_closing(self) -> WaitingOrder:
        self.send(ALFA, FlowClosing("ETH"), wait_minutes=30)
        ((_, order),) = self.waiting_store.orders
        return order


class _Unlocked:
    def hold(self, _account_id: UUID) -> _Unlocked:
        return self

    def __enter__(self) -> None:
        return None

    def __exit__(self, *_error: object) -> None:
        return None


def _stop_of(bench: Bench, flow_id: UUID) -> PlacedProtection:
    """A stop loss of the flow waiting on the exchange, as the platform recorded it when it placed it."""
    order = ProtectionOrder("ETH", ProtectionKind.STOP_LOSS, Direction.LONG, Decimal(2700))
    order_id = bench.protection_exchange.place(bench.access, order)
    return PlacedProtection(ACCOUNT, flow_id, "ETH", order.kind, order.trigger_price, order_id, order.client_order_id)


@pytest.fixture
def bench() -> Bench:
    return Bench()


def test_a_flow_closes_its_quota_alone_with_an_order_that_is_not_reduce_only(bench: Bench) -> None:
    bench.send(ALFA, FlowClosing("ETH"))

    (sent,) = bench.exchange.sent
    assert (sent.direction, sent.size, sent.reduce_only, sent.quota_entry_price) == (
        Direction.SHORT,
        Decimal(2),
        False,
        Decimal(3000),
    )
    assert bench.exclusion.held == [(ACCOUNT, "ETH")]
    assert bench.exclusion.holding == []
    assert bench.protected_flows() == [BETA]


def test_a_flow_without_a_quota_has_nothing_to_close(bench: Bench) -> None:
    bench.send(BETA, FlowClosing("ETH"))

    assert bench.exchange.sent == []


def test_an_opening_on_a_shared_asset_is_sent_with_the_lowest_leverage(bench: Bench) -> None:
    bench.send(BETA, FlowOpening("ETH", Direction.SHORT, Decimal(40), 5, NO_PROTECTION))

    (order,) = bench.orders.orders
    assert order.request.leverage == 2
    assert bench.exclusion.held == [(ACCOUNT, "ETH")]


def test_a_command_of_a_flow_closes_its_quota_and_leaves_the_protections_of_the_others(bench: Bench) -> None:
    source = OrderSource(OrderOrigin.MANUAL, "oid-anna", closing_flow_id=ALFA)

    closing = ordered(bench.close.execute(CloseExchangePositionCommand(ACCOUNT, "ETH", source)))

    assert (closing.order.request.market_order.quota_entry_price, closing.whole_position) == (Decimal(3000), True)
    assert bench.protected_flows() == [BETA]
    assert bench.exclusion.held == [(ACCOUNT, "ETH")]


def test_a_command_for_a_flow_without_a_quota_finds_no_position(bench: Bench) -> None:
    source = OrderSource(OrderOrigin.MANUAL, "oid-anna", closing_flow_id=BETA)

    with pytest.raises(NoOpenPositionError):
        bench.close.execute(CloseExchangePositionCommand(ACCOUNT, "ETH", source))

    assert bench.exclusion.holding == []


def test_the_cancellation_without_a_flow_takes_every_protection_of_the_asset(bench: Bench) -> None:
    bench.cancel.execute(CancelProtectionsCommand(ACCOUNT, "ETH"))

    assert bench.protected_flows() == []


def test_a_quota_closes_at_limit_and_once_executed_leaves_the_protections_of_the_others(bench: Bench) -> None:
    order = bench.waiting_closing()
    assert (order.order.direction, order.order.quota_entry_price, order.is_opening) == (
        Direction.SHORT,
        Decimal(3000),
        False,
    )

    bench.exchange.fill_limit(order.order, order.order.size)
    bench.follow.execute(FollowWaitingOrdersCommand(account_id=ACCOUNT))

    assert bench.protected_flows() == [BETA]
    assert [closing.flow_id for closing in bench.closings.closings] == [ALFA]


def test_what_is_left_of_a_closing_of_a_quota_goes_to_the_market_one_flow_at_a_time(bench: Bench) -> None:
    order = bench.waiting_closing()
    bench.exclusion.held.clear()
    bench.clock.current = AT + timedelta(minutes=31)

    bench.follow.execute(FollowWaitingOrdersCommand(account_id=ACCOUNT))

    (sent,) = bench.exchange.sent
    assert (sent.direction, sent.size, sent.quota_entry_price) == (Direction.SHORT, order.order.size, Decimal(3000))
    assert bench.exclusion.held == [(ACCOUNT, "ETH")]


def test_a_quota_opened_at_limit_is_protected_although_another_flow_has_its_stop(bench: Bench) -> None:
    stopped = ProtectionRequest(Decimal(3300), None, Decimal(0), None)
    bench.send(BETA, FlowOpening("ETH", Direction.SHORT, Decimal(40), 2, stopped), wait_minutes=30)
    ((_, order),) = bench.waiting_store.orders
    bench.protections.remove(ACCOUNT, "ETH", ProtectionKind.STOP_LOSS)
    bench.protections.add(_stop_of(bench, ALFA))
    bench.exchange.fill_limit(order.order, order.order.size)
    bench.exclusion.held.clear()

    bench.follow.execute(FollowWaitingOrdersCommand(account_id=ACCOUNT))

    assert BETA in bench.protected_flows()
    assert bench.exclusion.held == [(ACCOUNT, "ETH")]


def test_the_closing_of_the_account_of_quotas_that_cancel_each_other_out_sends_no_order(bench: Bench) -> None:
    quotas = (HeldQuota(ALFA, Decimal(2), Decimal(3000), 1), HeldQuota(BETA, Decimal(-2), Decimal(3100), 1))
    bench.quotas.quotas[ACCOUNT, "ETH"] = quotas
    order_id = uuid4()
    bench.offsets.closings[ACCOUNT, "ETH"] = OffsetQuotasClosing(order_id, Decimal(2), Decimal(100), AT)
    source = OrderSource(OrderOrigin.MANUAL, "oid-anna")

    closing = bench.close.execute(CloseExchangePositionCommand(ACCOUNT, "ETH", source))

    assert isinstance(closing, OffsetClosing)
    assert (closing.outcome.order_id, closing.outcome.filled_size, closing.outcome.whole_position) == (
        order_id,
        Decimal(2),
        True,
    )
    assert bench.exchange.sent == []
    assert bench.offsets.asked == [(ACCOUNT, "ETH", Decimal(1), closing.outcome.average_price)]
    assert bench.protected_flows() == []


def test_a_part_of_quotas_that_cancel_each_other_out_keeps_the_protections(bench: Bench) -> None:
    quotas = (HeldQuota(ALFA, Decimal(2), Decimal(3000), 1), HeldQuota(BETA, Decimal(-2), Decimal(3100), 1))
    bench.quotas.quotas[ACCOUNT, "ETH"] = quotas
    bench.offsets.closings[ACCOUNT, "ETH"] = OffsetQuotasClosing(uuid4(), Decimal(1), Decimal(0), AT)
    source = OrderSource(OrderOrigin.MANUAL, "oid-anna")

    closing = bench.close.execute(CloseExchangePositionCommand(ACCOUNT, "ETH", source, ClosingShare(50)))

    assert isinstance(closing, OffsetClosing)
    assert closing.outcome.whole_position is False
    assert set(bench.protected_flows()) == {ALFA, BETA}


def test_without_quotas_left_to_close_the_account_has_no_position(bench: Bench) -> None:
    bench.quotas.quotas[ACCOUNT, "ETH"] = (HeldQuota(ALFA, Decimal(2), Decimal(3000), 1),)

    with pytest.raises(NoOpenPositionError):
        bench.close.execute(CloseExchangePositionCommand(ACCOUNT, "ETH", OrderSource(OrderOrigin.MANUAL, "oid-anna")))
