"""The protections of the quotas of a shared asset and the check that watches the rest (R1.1.10, ADR
stop-delle-quote-sull-exchange-e-sorvegliati).
"""

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from autotrading.application.orders.align_quota_protections import (
    AlignQuotaProtectionsCommand,
    LevelChange,
    ProtectionRefusal,
)
from autotrading.application.orders.cancel_protections import CancelProtectionsUseCase
from autotrading.application.orders.close_exchange_position import (
    CloseExchangePositionCommand,
    CloseExchangePositionUseCase,
)
from autotrading.application.orders.errors import OrderExchangeUnavailableError
from autotrading.application.orders.guard_quota_stops import (
    GuardQuotaStopsCommand,
    GuardQuotaStopsUseCase,
    QuotaStopRecords,
)
from autotrading.application.orders.protect_flow_position import (
    ProtectFlowPositionCommand,
    ProtectFlowPositionUseCase,
    ProtectionOutcome,
)
from autotrading.application.orders.protect_open_positions import (
    ProtectOpenPositionsCommand,
    ProtectOpenPositionsUseCase,
)
from autotrading.application.orders.sending import RetriedCalls
from autotrading.application.orders.shared_assets import SharedAssets
from autotrading.application.orders.update_flow_protection import (
    UpdateFlowProtectionCommand,
    UpdateFlowProtectionUseCase,
)
from autotrading.domain.flows.asset_quota import AssetShare, HeldQuota, SharedAsset
from autotrading.domain.orders.client_order_id import ClientOrderId
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.execution import Execution
from autotrading.domain.orders.flow_order import FlowOpening, FlowUpdate
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.order import OrderOrigin, OrderSource
from autotrading.domain.orders.placed_protection import PlacedProtection
from autotrading.domain.orders.protection_kind import ProtectionKind
from autotrading.domain.orders.protection_note import ProtectionNote
from autotrading.domain.orders.protection_order import ProtectionOrder
from autotrading.domain.orders.protection_request import ProtectionRequest
from autotrading.domain.orders.slippage import Slippage
from tests.fakes.asset_orders_exclusion import InMemoryAssetOrdersExclusionAdapter
from tests.fakes.asset_quotas import FakeAssetQuotasAdapter
from tests.fakes.asset_share import FakeAssetShareAdapter
from tests.fakes.offset_quotas_closing import FakeOffsetQuotasClosingAdapter
from tests.fakes.order_exchange import FakeOrderExchangeAdapter
from tests.fakes.order_repository import InMemoryOrderRepositoryAdapter
from tests.fakes.pause import FakePauseAdapter
from tests.fakes.protection_exchange import FakeProtectionExchangeAdapter
from tests.fakes.protection_repository import InMemoryProtectionRepositoryAdapter, ProtectionStore
from tests.fakes.trading_access import TENANT, FakeTradingAccessAdapter
from tests.support.closings_of_exchange import ordered
from tests.support.exchange_connections import connection_of
from tests.support.retries import unlimited_retry
from tests.support.shared_assets import alignment
from tests.support.trading import HYPERLIQUID, new_access

ACCOUNT, ALFA, BETA = uuid4(), uuid4(), uuid4()
STOP, TAKE_PROFIT = ProtectionKind.STOP_LOSS, ProtectionKind.TAKE_PROFIT


@dataclass
class _Assets:
    assets: tuple[SharedAsset, ...]

    def execute(self) -> tuple[SharedAsset, ...]:
        return self.assets


class _Closings:
    def __init__(self) -> None:
        self.recorded: list[tuple[UUID, str, str, Execution]] = []

    def execute(self, flow_id: UUID, asset: str, protection: str, fill: Execution) -> None:
        self.recorded.append((flow_id, asset, protection, fill))


class Bench:
    """SOL shared by alfa, long 10 entered at 100, and beta, short 4: the account holds 6 long."""

    def __init__(self) -> None:
        self.exchange = FakeOrderExchangeAdapter()
        self.exchange.price_impact = Decimal(1)
        self.price(100)
        self.protection_exchange = FakeProtectionExchangeAdapter()
        self.protections = InMemoryProtectionRepositoryAdapter(ProtectionStore(), TENANT)
        self.orders = InMemoryOrderRepositoryAdapter()
        self.accesses = FakeTradingAccessAdapter()
        self.access = new_access()
        self.accesses.accesses[ACCOUNT] = self.access
        self.quotas = FakeAssetQuotasAdapter()
        self.shares = FakeAssetShareAdapter()
        self.exclusion = InMemoryAssetOrdersExclusionAdapter()
        self.shared = SharedAssets(self.shares, self.exclusion, self.quotas, FakeOffsetQuotasClosingAdapter())
        self.exchanges = {HYPERLIQUID: connection_of(self.exchange, self.protection_exchange)}
        self.align = alignment(self.exchanges, self.protections, self.shared)
        self.closings = _Closings()
        self.hold(alfa=10, beta=-4)

    def price(self, price: int) -> None:
        self.exchange.markets["SOL"] = Market("SOL", 20, 2, Decimal(price), Decimal(10))

    def hold(self, **sizes: int) -> None:
        """The quotas of the flows, and the net position they add up to on the exchange."""
        flows = {"alfa": ALFA, "beta": BETA}
        self.quotas.quotas[ACCOUNT, "SOL"] = tuple(
            HeldQuota(flows[name], Decimal(size), Decimal(100), 2) for name, size in sizes.items() if size
        )
        for name, flow_id in flows.items():
            size = Decimal(sizes.get(name, 0))
            self.shares.shares[ACCOUNT, flow_id, "SOL"] = AssetShare(size, Decimal(100), 2, 2)
        net = sum(sizes.values())
        self.exchange.positions.clear()
        if net:
            direction = Direction.LONG if net > 0 else Direction.SHORT
            self.exchange.hold(self.access, HeldPosition("SOL", direction, Decimal(abs(net)), 2, Decimal(100)))

    def aligned(self, *changes: LevelChange) -> tuple[ProtectionRefusal, ...] | None:
        calls = RetriedCalls(unlimited_retry(FakePauseAdapter()))
        return self.align.execute(AlignQuotaProtectionsCommand(self.access, ACCOUNT, "SOL", calls, changes))

    def guard(self) -> None:
        GuardQuotaStopsUseCase(
            _Assets((SharedAsset(ACCOUNT, "SOL"),)),
            self.accesses.use_case,
            self.exchanges,
            QuotaStopRecords(self.protections, self.orders, self.closings),
            Slippage.default(),
            self.shared,
            self.align,
            unlimited_retry(FakePauseAdapter()),
        ).execute(GuardQuotaStopsCommand())

    def resting(self) -> list[tuple[ProtectionKind, Decimal, Decimal | None]]:
        address = self.access.value("account_address")
        return [(each.kind, each.trigger_price, each.size) for each in self.protection_exchange.of(address, "SOL")]

    def recorded(self) -> list[tuple[UUID, ProtectionKind, Decimal, Decimal | None]]:
        return sorted(
            (each.flow_id, each.kind, each.trigger_price, each.size) for each in self.protections.placed(ACCOUNT, "SOL")
        )


def level(flow_id: UUID, price: int | None, kind: ProtectionKind = STOP) -> LevelChange:
    return LevelChange(flow_id, kind, None if price is None else Decimal(price))


@pytest.fixture
def bench() -> Bench:
    return Bench()


def test_nothing_is_done_for_an_asset_not_shared(bench: Bench) -> None:
    bench.quotas.quotas.clear()

    assert bench.aligned(level(ALFA, 80)) is None
    assert (bench.resting(), bench.recorded()) == ([], [])


def test_the_quota_along_the_position_waits_on_the_exchange_for_the_net_quantity(bench: Bench) -> None:
    assert bench.aligned(level(ALFA, 80), level(BETA, 130)) == ()

    assert bench.resting() == [(STOP, Decimal(80), Decimal(6))]
    assert bench.recorded() == sorted([(ALFA, STOP, Decimal(80), Decimal(6)), (BETA, STOP, Decimal(130), None)])


def test_an_aligned_asset_sends_nothing_more(bench: Bench) -> None:
    bench.aligned(level(ALFA, 80), level(BETA, 130))

    bench.aligned()

    assert len(bench.protection_exchange.placed) == 1
    assert bench.protection_exchange.cancelled == []


def test_a_new_quantity_replaces_the_order_placing_the_new_one_first(bench: Bench) -> None:
    bench.aligned(level(ALFA, 80))
    bench.hold(alfa=10)

    bench.aligned()

    assert bench.resting() == [(STOP, Decimal(80), Decimal(10))]
    assert len(bench.protection_exchange.cancelled) == 1


def test_a_refused_level_leaves_the_previous_one_in_force(bench: Bench) -> None:
    bench.aligned(level(ALFA, 80))
    bench.protection_exchange.rejections[STOP] = "no"

    refusals = bench.aligned(level(ALFA, 90))

    assert refusals == (ProtectionRefusal(ALFA, STOP, "no"),)
    assert bench.resting() == [(STOP, Decimal(80), Decimal(6))]
    assert bench.recorded() == [(ALFA, STOP, Decimal(80), Decimal(6))]


def test_a_removed_level_and_a_flow_without_a_quota_lose_their_protections(bench: Bench) -> None:
    bench.aligned(level(ALFA, 80), level(ALFA, 150, TAKE_PROFIT), level(BETA, 130))
    bench.hold(alfa=10)

    bench.aligned(level(ALFA, None, TAKE_PROFIT))

    assert bench.resting() == [(STOP, Decimal(80), Decimal(10))]
    assert bench.recorded() == [(ALFA, STOP, Decimal(80), Decimal(10))]


def test_a_level_the_price_reached_is_left_to_the_exchange(bench: Bench) -> None:
    bench.aligned(level(ALFA, 80))
    bench.price(79)
    bench.hold(alfa=10)

    bench.aligned()

    assert bench.resting() == [(STOP, Decimal(80), Decimal(6))]


def test_a_protection_of_the_whole_position_is_replaced_by_one_of_the_quota(bench: Bench) -> None:
    bench.protections.add(PlacedProtection(ACCOUNT, ALFA, "SOL", STOP, Decimal(80), "old", ClientOrderId.new()))

    bench.aligned()

    assert bench.resting() == [(STOP, Decimal(80), Decimal(6))]


def test_the_check_closes_a_quota_against_the_position_with_an_order_of_its_quantity(bench: Bench) -> None:
    bench.aligned(level(ALFA, 80), level(BETA, 130))
    bench.price(130)

    bench.guard()

    (order,) = bench.orders.orders
    sent = order.request.market_order
    assert (sent.direction, sent.size, sent.reduce_only) == (Direction.LONG, Decimal(4), False)
    assert (order.request.source.origin, order.request.source.flow_id) == (OrderOrigin.FLOW, BETA)
    ((flow_id, asset, protection, fill),) = bench.closings.recorded
    assert (flow_id, asset, protection, fill.realized_pnl) == (BETA, "SOL", "STOP_LOSS", Decimal(-120))


def test_the_check_closes_only_the_part_the_exchange_does_not_cover(bench: Bench) -> None:
    bench.aligned(level(ALFA, 80))
    bench.price(80)

    bench.guard()

    assert [order.request.market_order.size for order in bench.orders.orders] == [Decimal(4)]
    # A part of the quota is closed: its history waits for the rest.
    assert bench.closings.recorded == []


def test_the_check_leaves_a_covered_quota_to_the_exchange(bench: Bench) -> None:
    bench.hold(alfa=10)
    bench.aligned(level(ALFA, 80))
    bench.price(70)

    bench.guard()

    assert bench.orders.orders == []


def test_the_check_leaves_a_protection_of_the_whole_position_to_the_exchange(bench: Bench) -> None:
    bench.hold(alfa=10)
    order = ProtectionOrder("SOL", STOP, Direction.LONG, Decimal(80))
    order_id = bench.protection_exchange.place(bench.access, order)
    bench.protections.add(PlacedProtection(ACCOUNT, ALFA, "SOL", STOP, Decimal(80), order_id, order.client_order_id))
    bench.price(70)

    bench.guard()

    assert bench.orders.orders == []


def test_the_check_closes_at_the_take_profit(bench: Bench) -> None:
    bench.aligned(level(BETA, 70, TAKE_PROFIT))
    bench.price(70)

    bench.guard()

    assert [record[2] for record in bench.closings.recorded] == ["TAKE_PROFIT"]


def test_the_check_records_a_refused_closing_without_history(bench: Bench) -> None:
    bench.aligned(level(BETA, 130))
    bench.price(130)
    bench.exchange.rejection = "no margin"

    bench.guard()

    assert [order.execution for order in bench.orders.orders] == [None]
    assert bench.closings.recorded == []


def test_the_check_holds_the_asset_and_an_exchange_that_does_not_answer_waits_for_the_next(bench: Bench) -> None:
    bench.aligned(level(BETA, 130))
    bench.exchange.reachable = False

    bench.guard()

    assert bench.exclusion.held == [(ACCOUNT, "SOL")]
    assert bench.orders.orders == []


def test_the_check_skips_an_asset_no_longer_shared(bench: Bench) -> None:
    bench.quotas.quotas.clear()

    bench.guard()

    assert bench.orders.orders == []


def test_the_default_stop_of_a_quota_without_one_is_set_with_the_other_protections(bench: Bench) -> None:
    use_case = ProtectOpenPositionsUseCase(
        bench.accesses.use_case,
        bench.exchanges,
        bench.protections,
        unlimited_retry(FakePauseAdapter()),
        bench.shared,
        bench.align,
    )
    command = ProtectOpenPositionsCommand(ACCOUNT, ALFA, ("SOL",), Decimal(5))

    assert (use_case.execute(command), use_case.execute(command)) == ((), ())
    assert bench.resting() == [(STOP, Decimal(95), Decimal(6))]


def test_a_refused_default_stop_of_a_quota_is_noted(bench: Bench) -> None:
    bench.protection_exchange.rejections[STOP] = "no"
    use_case = ProtectOpenPositionsUseCase(
        bench.accesses.use_case,
        bench.exchanges,
        bench.protections,
        unlimited_retry(FakePauseAdapter()),
        bench.shared,
        bench.align,
    )

    notes = use_case.execute(ProtectOpenPositionsCommand(ACCOUNT, ALFA, ("SOL",), Decimal(5)))

    assert notes == (ProtectionNote("SOL", "stop loss non piazzato su SOL, no"),)


def test_no_default_stop_for_a_flow_without_one_or_without_a_quota(bench: Bench) -> None:
    use_case = ProtectOpenPositionsUseCase(
        bench.accesses.use_case,
        bench.exchanges,
        bench.protections,
        unlimited_retry(FakePauseAdapter()),
        bench.shared,
        bench.align,
    )

    use_case.execute(ProtectOpenPositionsCommand(ACCOUNT, ALFA, ("SOL",), Decimal(0)))
    use_case.execute(ProtectOpenPositionsCommand(ACCOUNT, uuid4(), ("SOL",), Decimal(5)))

    assert bench.recorded() == []


def update(bench: Bench, flow_id: UUID, stop: int | None, target: int | None, *, remove: bool = False) -> list[str]:
    protection = ProtectionRequest(
        None if stop is None else Decimal(stop), None if target is None else Decimal(target), Decimal(0), None
    )
    command = UpdateFlowProtectionCommand(
        bench.access,
        ACCOUNT,
        flow_id,
        FlowUpdate("SOL", protection, remove_target=remove),
        RetriedCalls(unlimited_retry(FakePauseAdapter())),
    )
    use_case = UpdateFlowProtectionUseCase(bench.exchanges, bench.protections, bench.shared, bench.align)
    return [note.text for note in use_case.execute(command)]


def test_an_update_moves_the_level_of_the_quota_of_the_flow_alone(bench: Bench) -> None:
    bench.aligned(level(ALFA, 80), level(BETA, 130))

    notes = update(bench, BETA, 125, 70)

    assert notes == ["stop SOL da 130 a 125", "obiettivo SOL da nessuno a 70"]
    assert bench.resting() == [(STOP, Decimal(80), Decimal(6))]
    assert update(bench, BETA, 125, None, remove=True) == ["obiettivo SOL da 70 a nessuno"]
    assert bench.recorded() == sorted([(ALFA, STOP, Decimal(80), Decimal(6)), (BETA, STOP, Decimal(125), None)])


def test_an_update_the_exchange_refuses_is_noted_and_changes_nothing(bench: Bench) -> None:
    bench.aligned(level(ALFA, 80))
    bench.protection_exchange.rejections[STOP] = "no"

    assert update(bench, ALFA, 90, None) == ["stop SOL non aggiornato, no"]
    assert bench.recorded() == [(ALFA, STOP, Decimal(80), Decimal(6))]


def protect(bench: Bench, stop: int | None, target: int | None) -> ProtectionOutcome:
    """The opening of alfa just executed at 100 on the shared asset, protected with the levels of the agent."""
    request = ProtectionRequest(
        None if stop is None else Decimal(stop), None if target is None else Decimal(target), Decimal(0), None
    )
    command = ProtectFlowPositionCommand(
        bench.access,
        ACCOUNT,
        ALFA,
        OrderSource(OrderOrigin.FLOW, "cycle"),
        FlowOpening("SOL", Direction.LONG, Decimal(1000), 2, request),
        Decimal(100),
        bench.exchange.markets["SOL"],
        RetriedCalls(unlimited_retry(FakePauseAdapter())),
    )
    use_case = ProtectFlowPositionUseCase(
        bench.exchanges, bench.protections, bench.orders, Slippage.default(), bench.shared, bench.align
    )
    return use_case.execute(command)


def test_an_opening_on_a_shared_asset_sets_the_levels_of_the_quota_of_the_flow(bench: Bench) -> None:
    outcome = protect(bench, 80, 150)

    assert (outcome.closing, outcome.notes) == (None, ())
    assert bench.resting() == [(STOP, Decimal(80), Decimal(6)), (TAKE_PROFIT, Decimal(150), Decimal(6))]


def test_a_stop_of_a_quota_the_exchange_refuses_closes_the_quota(bench: Bench) -> None:
    bench.protection_exchange.rejections[STOP] = "no"

    outcome = protect(bench, 80, None)

    assert outcome.closing is not None
    assert outcome.closing.request.market_order.size == Decimal(10)
    assert [note.text for note in outcome.notes] == ["posizione SOL chiusa: stop loss non piazzato, no"]


def test_a_take_profit_of_a_quota_the_exchange_refuses_leaves_the_quota_open(bench: Bench) -> None:
    bench.protection_exchange.rejections[TAKE_PROFIT] = "no"

    outcome = protect(bench, 80, 150)

    assert outcome.closing is None
    assert [note.text for note in outcome.notes] == ["take profit non piazzato su SOL, no"]


class _FailingAlignment:
    def execute(self, _command: AlignQuotaProtectionsCommand) -> None:
        raise OrderExchangeUnavailableError


def test_a_closing_done_is_not_undone_by_protections_that_cannot_be_set(
    bench: Bench, caplog: pytest.LogCaptureFixture
) -> None:
    close = CloseExchangePositionUseCase(
        bench.accesses.use_case,
        bench.exchanges,
        bench.orders,
        Slippage.default(),
        CancelProtectionsUseCase(bench.accesses.use_case, bench.exchanges, bench.protections),
        bench.shared,
        _FailingAlignment(),  # type: ignore[arg-type]  # only execute is called
        unlimited_retry(FakePauseAdapter()),
    )
    source = OrderSource(OrderOrigin.MANUAL, "oid-anna", closing_flow_id=ALFA)

    closing = ordered(close.execute(CloseExchangePositionCommand(ACCOUNT, "SOL", source)))

    assert closing.order.execution is not None
    assert "protezioni delle quote lasciate al controllo successivo" in caplog.text


def test_a_quota_with_its_stop_keeps_it_and_takes_no_default_one(bench: Bench) -> None:
    bench.aligned(level(ALFA, 80))
    use_case = ProtectOpenPositionsUseCase(
        bench.accesses.use_case,
        bench.exchanges,
        bench.protections,
        unlimited_retry(FakePauseAdapter()),
        bench.shared,
        bench.align,
    )

    use_case.execute(ProtectOpenPositionsCommand(ACCOUNT, ALFA, ("SOL",), Decimal(5)))

    assert bench.resting() == [(STOP, Decimal(80), Decimal(6))]
