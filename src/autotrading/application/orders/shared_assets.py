from collections.abc import Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from autotrading.application.orders.ports import (
    AssetOrdersExclusionPort,
    AssetQuotasPort,
    AssetSharePort,
    HeldQuotaPort,
    OffsetClosingPort,
    OffsetQuotasClosingPort,
    OrderExchangePort,
)
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.trading_access import TradingAccess


@dataclass(frozen=True, slots=True)
class SharedAssets:
    """The assets the flows of an account share, as the orders of a flow meet them: on one of them the position of a
    flow is its quota, the leverage is the lowest of the flows and one order at a time is sent (R1.1.10, ADR
    aperture-e-chiusure-di-un-flusso-sulla-sua-quota). An asset a flow has alone is what the exchange shows.
    """

    shares: AssetSharePort
    exclusion: AssetOrdersExclusionPort
    every_quota: AssetQuotasPort
    offsets: OffsetQuotasClosingPort

    def quotas(self, account_id: UUID, asset: str) -> Sequence[HeldQuotaPort] | None:
        """The quotas of the flows on a shared asset of the account; None for an asset not shared."""
        return self.every_quota.execute(account_id, asset)

    def close_offsetting(
        self, account_id: UUID, asset: str, fraction: Decimal, price: Decimal
    ) -> OffsetClosingPort | None:
        """Closes the quotas of the asset that cancel each other out: the account has no position to close."""
        return self.offsets.execute(account_id, asset, fraction, price)

    def held(self, account_id: UUID, asset: str) -> AbstractContextManager[None]:
        return self.exclusion.hold(account_id, asset)

    def position(
        self,
        exchange: OrderExchangePort,
        access: TradingAccess,
        holder: tuple[UUID, UUID | None],
        asset: str,
    ) -> HeldPosition | None:
        """The position of the flow on the asset of the account, both given by the holder; without a flow, that of
        the account.
        """
        account_id, flow_id = holder
        share = None if flow_id is None else self.shares.execute(account_id, flow_id, asset)
        if share is None:
            return exchange.position(access, asset)
        if not share.size:
            return None
        direction = Direction.of_size(share.size)
        return HeldPosition(asset, direction, abs(share.size), share.leverage, share.entry_price, quota=True)

    def leverage(self, account_id: UUID, flow_id: UUID, asset: str, wanted: int) -> int:
        """The leverage an opening of the flow is sent with."""
        share = self.shares.execute(account_id, flow_id, asset)
        return wanted if share is None else min(wanted, share.lowest_leverage)
