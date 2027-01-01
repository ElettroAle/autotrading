import logging
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from autotrading.application.orders.align_quota_protections import (
    AlignQuotaProtectionsCommand,
    AlignQuotaProtectionsUseCase,
)
from autotrading.application.orders.open_trading_access import OpenTradingAccessCommand, OpenTradingAccessUseCase
from autotrading.application.orders.ports import (
    ExchangeConnection,
    HeldQuotaPort,
    OrderRepositoryPort,
    ProtectionRepositoryPort,
    QuotaStopClosingPort,
    SendingRetryPort,
    SharedAssetPort,
    SharedAssetsListPort,
)
from autotrading.application.orders.sending import (
    OrderSending,
    RetriedCalls,
    supported_exchange,
    waiting_order_ids,
)
from autotrading.application.orders.shared_assets import SharedAssets
from autotrading.domain.errors import AutotradingError
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.order import OrderOrigin, OrderRequest, OrderSource
from autotrading.domain.orders.placed_protection import PlacedProtection
from autotrading.domain.orders.protection_order import level_reached
from autotrading.domain.orders.slippage import Slippage
from autotrading.domain.orders.trading_access import TradingAccess

ZERO = Decimal(0)
operations = logging.getLogger("autotrading.orders")


@dataclass(frozen=True, slots=True)
class GuardQuotaStopsCommand:
    """A check of the worker on the quotas of the shared assets of the tenant, at the prices of now."""


@dataclass(frozen=True, slots=True)
class QuotaStopRecords:
    """The levels of the quotas, the orders that close them and the history of their flows."""

    protections: ProtectionRepositoryPort
    orders: OrderRepositoryPort
    closings: QuotaStopClosingPort


@dataclass(frozen=True, slots=True)
class _Watch:
    asset: str
    account_id: UUID
    access: TradingAccess
    exchange: ExchangeConnection
    calls: RetriedCalls


class GuardQuotaStopsUseCase:
    """Every minute, the platform watches the stop loss and the take profit of the quotas of the shared assets that do
    not wait on the exchange: those against the position of the account, and the parts of a quota left uncovered. A
    level the price reached closes that part with an order of its quantity; then what waits on the exchange is set
    again (R1.1.10, ADR stop-delle-quote-sull-exchange-e-sorvegliati).

    An error on one asset leaves the others going, and the next check tries again.
    """

    def __init__(  # noqa: PLR0913, PLR0917 - the assets to watch, the account, the exchange and the records
        self,
        assets: SharedAssetsListPort,
        access: OpenTradingAccessUseCase,
        exchanges: Mapping[str, ExchangeConnection],
        records: QuotaStopRecords,
        slippage: Slippage,
        shared: SharedAssets,
        align: AlignQuotaProtectionsUseCase,
        retry: SendingRetryPort,
    ) -> None:
        self._assets = assets
        self._access = access
        self._exchanges = exchanges
        self._records = records
        self._slippage = slippage
        self._shared = shared
        self._align = align
        self._retry = retry

    def execute(self, command: GuardQuotaStopsCommand) -> None:  # noqa: ARG002 - a check carries no data
        for asset in self._assets.execute():
            self._guard_apart(asset)

    def _guard_apart(self, shared: SharedAssetPort) -> None:
        try:
            with self._shared.held(shared.account_id, shared.asset):
                self._guard(shared)
        except AutotradingError as error:
            operations.warning(
                "sorveglianza degli stop delle quote interrotta",
                extra={"account_id": str(shared.account_id), "coin": shared.asset, "error": str(error)},
            )

    def _guard(self, shared: SharedAssetPort) -> None:
        access = self._access.execute(OpenTradingAccessCommand(shared.account_id))
        watch = _Watch(
            shared.asset,
            shared.account_id,
            access,
            supported_exchange(self._exchanges, access.exchange),
            RetriedCalls(self._retry),
        )
        quotas = self._shared.quotas(shared.account_id, shared.asset)
        if quotas is None:
            return
        for quota in quotas:
            self._close_if_reached(watch, quota)
        self._align.execute(AlignQuotaProtectionsCommand(access, shared.account_id, shared.asset, watch.calls))

    def _close_if_reached(self, watch: _Watch, quota: HeldQuotaPort) -> None:
        direction = Direction.of_size(quota.size)
        price = watch.exchange.market.market(watch.asset).mid_price
        recorded = self._records.protections.placed(watch.account_id, watch.asset)
        reached = next(
            (
                protection
                for protection in recorded
                if protection.flow_id == quota.flow_id
                and level_reached(protection.kind, direction, protection.trigger_price, price)
            ),
            None,
        )
        if reached is None:
            return
        size = abs(quota.size) - self._waiting_on_exchange(watch, quota, reached)
        if size > ZERO:
            self._close(watch, quota, reached, size)

    @staticmethod
    def _waiting_on_exchange(watch: _Watch, quota: HeldQuotaPort, protection: PlacedProtection) -> Decimal:
        """The quantity of the quota the exchange still has to execute by itself. A protection of the whole position,
        placed before the asset was shared and not replaced yet, takes the whole quota.
        """
        waiting = waiting_order_ids(watch.exchange.protections, watch.access, watch.asset)
        if protection.exchange_order_id not in waiting:
            return ZERO
        return abs(quota.size) if protection.size is None else protection.size

    def _close(self, watch: _Watch, quota: HeldQuotaPort, reached: PlacedProtection, size: Decimal) -> None:
        direction = Direction.of_size(quota.size)
        held = HeldPosition(watch.asset, direction, abs(quota.size), quota.leverage, quota.entry_price, quota=True)
        # Between the cycles: the closing belongs to the flow, and to no cycle of it.
        source = OrderSource(OrderOrigin.FLOW, closing_flow_id=quota.flow_id)
        closing = held.closing_order(self._slippage, size)
        request = OrderRequest(watch.account_id, source, quota.leverage, closing)
        market = watch.exchange.market.order_market(watch.asset)
        sending = OrderSending(watch.exchange.account, watch.access, request, market)
        order = watch.calls.run(watch.asset, sending.attempt)
        self._records.orders.add(order)
        execution = order.flow_execution
        if execution is None or held.takes_part(execution.filled_size):
            return
        self._records.closings.execute(quota.flow_id, watch.asset, reached.kind.name, execution)
