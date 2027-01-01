"""SOL shared by two flows on fakes, with the protections of their quotas and the check that watches them."""

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID, uuid4

from autotrading.application.orders.align_quota_protections import (
    AlignQuotaProtectionsCommand,
    LevelChange,
    ProtectionRefusal,
)
from autotrading.application.orders.guard_quota_stops import (
    GuardQuotaStopsCommand,
    GuardQuotaStopsUseCase,
    QuotaStopRecords,
)
from autotrading.application.orders.sending import RetriedCalls
from autotrading.application.orders.shared_assets import SharedAssets
from autotrading.domain.flows.asset_quota import AssetShare, HeldQuota, SharedAsset
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.execution import Execution
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.protection_kind import ProtectionKind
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
from tests.support.exchange_connections import connection_of
from tests.support.retries import unlimited_retry
from tests.support.shared_assets import alignment
from tests.support.trading import HYPERLIQUID, new_access

ACCOUNT, ALFA, BETA = uuid4(), uuid4(), uuid4()
STOP, TAKE_PROFIT = ProtectionKind.STOP_LOSS, ProtectionKind.TAKE_PROFIT


@dataclass
class Assets:
    assets: tuple[SharedAsset, ...]

    def execute(self) -> tuple[SharedAsset, ...]:
        return self.assets


class Closings:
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
        self.closings = Closings()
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
            Assets((SharedAsset(ACCOUNT, "SOL"),)),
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
