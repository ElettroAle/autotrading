"""Who follows the orders at limit still waiting, composed on fakes as the worker composes it (R1.5.6, ADR
ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti).
"""

from collections.abc import Mapping
from dataclasses import dataclass, field

from autotrading.application.flows.transient_retry import TransientRetry
from autotrading.application.orders.cancel_protections import CancelProtectionsUseCase
from autotrading.application.orders.execute_flow_orders import ExecuteFlowOrdersUseCase, FlowOrderProtection
from autotrading.application.orders.follow_flow_orders import FlowOrderFollowers, FollowFlowOrdersUseCase
from autotrading.application.orders.follow_waiting_orders import (
    FollowWaitingOrdersUseCase,
    WaitingOrderActions,
    WaitingOrderGuards,
    WaitingOrderRecords,
)
from autotrading.application.orders.open_trading_access import OpenTradingAccessUseCase
from autotrading.application.orders.place_waiting_order import PlaceWaitingOrderUseCase
from autotrading.application.orders.ports import (
    ExchangeConnection,
    OrderRepositoryPort,
    ProtectionRepositoryPort,
    WaitingOrdersExclusionPort,
)
from autotrading.application.orders.protect_flow_position import ProtectFlowPositionUseCase
from autotrading.application.orders.shared_assets import SharedAssets
from autotrading.application.orders.update_flow_protection import UpdateFlowProtectionUseCase
from autotrading.domain.orders.slippage import Slippage
from tests.fakes.cycles import FakeClockAdapter
from tests.fakes.pause import FakePauseAdapter
from tests.fakes.waiting_orders import InMemoryWaitingOrderRepositoryAdapter
from tests.support.shared_assets import alignment, no_shared_assets


@dataclass(frozen=True, slots=True)
class WaitingOrdersWorker:
    """What the worker holds to follow the orders of a tenant: its access, its exchanges, what it remembers, its clock
    and the exclusion of its accounts.
    """

    access: OpenTradingAccessUseCase
    exchanges: Mapping[str, ExchangeConnection]
    orders: OrderRepositoryPort
    protections: ProtectionRepositoryPort
    waiting: InMemoryWaitingOrderRepositoryAdapter
    slippage: Slippage
    clock: FakeClockAdapter
    lock: WaitingOrdersExclusionPort
    shared: SharedAssets = field(default_factory=no_shared_assets)

    def follow_with(self, followers: FlowOrderFollowers) -> FollowWaitingOrdersUseCase:
        retry = TransientRetry(FakePauseAdapter(), self.clock)
        align = alignment(self.exchanges, self.protections, self.shared)
        protection = FlowOrderProtection(
            ProtectFlowPositionUseCase(
                self.exchanges, self.protections, self.orders, self.slippage, self.shared, align
            ),
            CancelProtectionsUseCase(self.access, self.exchanges, self.protections),
            UpdateFlowProtectionUseCase(self.exchanges, self.protections, self.shared, align),
            align,
        )
        placing = PlaceWaitingOrderUseCase(self.exchanges, self.waiting, self.orders, self.slippage, self.clock)
        execute = ExecuteFlowOrdersUseCase(
            self.access, self.exchanges, self.orders, self.slippage, protection, retry, placing, self.shared
        )
        return FollowWaitingOrdersUseCase(
            self.access,
            self.exchanges,
            self.slippage,
            WaitingOrderRecords(self.waiting, self.orders, self.protections, self.waiting),
            WaitingOrderActions(protection, execute, FollowFlowOrdersUseCase(followers)),
            WaitingOrderGuards(self.lock, retry, self.clock, self.shared),
        )
