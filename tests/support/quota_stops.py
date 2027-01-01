"""The stops of the quotas as the platform keeps them: the flows of one account send their orders with the order use
case of the platform, the exchange executes the protections waiting on it when the price reaches them, and the check of
every minute watches the rest (R1.1.10).
"""

from dataclasses import replace
from decimal import Decimal

from autotrading.application.flows.change_flow_status import ChangeFlowStatusCommand
from autotrading.application.flows.list_shared_assets import ListSharedAssetsUseCase
from autotrading.application.flows.record_protection_closing import RecordProtectionClosingUseCase
from autotrading.application.flows.record_quota_stop_closing import RecordQuotaStopClosingUseCase
from autotrading.application.orders.guard_quota_stops import (
    GuardQuotaStopsCommand,
    GuardQuotaStopsUseCase,
    QuotaStopRecords,
)
from autotrading.application.orders.open_trading_access import OpenTradingAccessUseCase
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_action import FlowAction
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.flow_order import FlowOpening
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.protection_kind import ProtectionKind
from autotrading.domain.orders.protection_order import ProtectionOrder
from autotrading.domain.orders.protection_request import ProtectionRequest
from autotrading.domain.orders.slippage import Slippage
from autotrading.domain.orders.trading_access import TradingAccess
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.account_repository import InMemoryAccountRepositoryAdapter
from tests.fakes.closed_position_repository import InMemoryClosedPositionRepositoryAdapter
from tests.fakes.exit_plan_repository import InMemoryExitPlanRepositoryAdapter
from tests.fakes.flow_openings import InMemoryFlowOpeningsAdapter
from tests.fakes.flow_repository import InMemoryFlowRepositoryAdapter
from tests.fakes.pause import FakePauseAdapter
from tests.fakes.position_closed_notices import FakePositionClosedNoticeAdapter
from tests.fakes.protection_repository import InMemoryProtectionRepositoryAdapter
from tests.support.lifecycle_steps import Lifecycle, add_flow
from tests.support.platform import Platform
from tests.support.retries import unlimited_retry
from tests.support.shared_assets import alignment
from tests.support.shared_positions import ASSET, PRICE, SharedPositions

LEVERAGE = 2


class QuotaStops:
    def __init__(self, platform: Platform, flow_names: tuple[str, ...]) -> None:
        self.platform = platform
        self.positions = SharedPositions(platform)
        platform.order_exchange.price_impact = Decimal(1)
        # What the user is told of the quotas the check closed.
        self.notices = FakePositionClosedNoticeAdapter()
        lifecycle = Lifecycle()
        self.flows = {name: self._started(lifecycle, name) for name in flow_names}
        self.tenant_id: TenantId = next(iter(self.flows.values())).tenant_id

    def _started(self, lifecycle: Lifecycle, name: str) -> Flow:
        created = add_flow(self.platform, lifecycle, "anna", name, assets=(ASSET,), capital=Decimal(400))
        self.platform.use_cases_of("anna").change_flow_status.execute(
            ChangeFlowStatusCommand(created.id, FlowAction.START)
        )
        return created

    def opens(self, name: str, direction: Direction, size: Decimal, stop: Decimal | None) -> None:
        self.price(PRICE)
        protection = ProtectionRequest(stop, None, Decimal(0), None)
        self.positions.send(self.flows[name], FlowOpening(ASSET, direction, size * PRICE, LEVERAGE, protection))

    def closes(self, name: str) -> None:
        self.positions.closes(self.flows[name])

    def price(self, price: Decimal) -> None:
        markets = self.platform.order_exchange.markets
        markets[ASSET] = replace(markets[ASSET], mid_price=price)

    def reaches(self, price: Decimal) -> None:
        """The price moves: the exchange executes the protections it reached, then the platform checks its own."""
        self.price(price)
        for (address, asset), resting in list(self.platform.protection_exchange.resting.items()):
            for each in [each for each in resting if each.order.reached_by(price)]:
                resting.remove(each)
                self._executed_by_the_exchange(address, asset, each.order)
        self.check()

    def check(self) -> None:
        """The check of the quotas of every minute (bootstrap.guard_quota_stops)."""
        platform, tenant_id = self.platform, self.tenant_id
        access = OpenTradingAccessUseCase(
            InMemoryAccountRepositoryAdapter(platform.accounts, tenant_id), platform.credential_opener()
        )
        exchanges = platform.order_connections(tenant_id)
        protections = InMemoryProtectionRepositoryAdapter(platform.protections, tenant_id)
        flows = InMemoryFlowRepositoryAdapter(platform.flows, tenant_id)
        shared = platform.shared_assets(tenant_id)
        history = RecordProtectionClosingUseCase(
            flows,
            InMemoryFlowOpeningsAdapter(platform.orders_of(tenant_id)),
            InMemoryClosedPositionRepositoryAdapter(platform.closed_positions, tenant_id),
            self.notices,
            InMemoryExitPlanRepositoryAdapter(platform.exit_plans, tenant_id),
            platform.cancel_protections(tenant_id),
        )
        GuardQuotaStopsUseCase(
            ListSharedAssetsUseCase(flows, platform.ledger),
            access,
            exchanges,
            QuotaStopRecords(protections, platform.orders_of(tenant_id), RecordQuotaStopClosingUseCase(history)),
            Slippage.default(),
            shared,
            alignment(exchanges, protections, shared),
            unlimited_retry(FakePauseAdapter()),
        ).execute(GuardQuotaStopsCommand())

    def quota(self, name: str) -> Decimal | None:
        """The quota of the flow, signed, as the platform records it; None without one."""
        account_id = self.flows[name].assigned_account_id
        recorded = self.platform.ledger.quotas_of(account_id)
        return next((quota.size for quota in recorded if quota.flow_id == self.flows[name].id), None)

    def exchange_size(self) -> Decimal:
        """The one position of the exchange on the asset, signed."""
        held = self.positions.held()
        if held is None:
            return Decimal(0)
        return held.size if held.direction is Direction.LONG else -held.size

    def stops_on_exchange(self) -> dict[str, Decimal | None]:
        """The flows with a stop waiting on the exchange, each with the quantity it takes."""
        names = {flow.id.value: name for name, flow in self.flows.items()}
        client_ids = {
            protection.client_order_id: names[protection.flow_id] for _, protection in self.platform.protections.placed
        }
        return {
            client_ids[each.order.client_order_id]: each.order.size
            for resting in self.platform.protection_exchange.resting.values()
            for each in resting
            if each.order.kind is ProtectionKind.STOP_LOSS
        }

    def _executed_by_the_exchange(self, address: str, asset: str, order: ProtectionOrder) -> None:
        exchange = self.platform.order_exchange
        accesses: list[TradingAccess] = exchange.signers
        access = next(each for each in accesses if each.value("account_address") == address)
        size = order.size or exchange.positions[address, asset].size
        closing = MarketOrder(
            asset, order.closing_direction, size, Slippage.default(), reduce_only=True, id=order.client_order_id
        )
        exchange.price_impact = Decimal(1)
        exchange.place_market_order(access, closing, exchange.markets[asset])
