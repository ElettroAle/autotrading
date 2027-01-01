from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal

from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.errors import ClosingBelowMinimumError, OrderSizeBelowStepError
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.slippage import Slippage


@dataclass(frozen=True, slots=True)
class HeldPosition:
    """A position open on the exchange for an asset, as the exchange reports it."""

    coin: str
    direction: Direction
    size: Decimal
    leverage: int
    # The average price the position was opened at: where the default protection is measured from (R3.1.2).
    entry_price: Decimal
    # The quota of a flow on a shared asset: a part of the position of the account, with its own entry (R1.1.10).
    quota: bool = False

    def closing_size(self, fraction: Decimal, market: Market) -> Decimal:
        """The size a close of the fraction of the position takes, rounded down to the step of the exchange: the whole
        size when what would be left is worth less than the exchange minimum; a part worth less than it is refused
        (R5.4.1, ADR chiusura-parziale-in-percentuale).
        """
        if fraction >= 1:
            return self.size
        size = self._part_or_whole((self.size * fraction).quantize(market.size_step, rounding=ROUND_DOWN), market)
        if not self.takes_part(size):
            return size
        if size <= 0:
            raise OrderSizeBelowStepError(self.coin, market.size_step)
        if market.below_minimum(size):
            raise ClosingBelowMinimumError(self.coin, market.min_order_value)
        return size

    def rest_of_part(self, missing: Decimal, market: Market) -> Decimal | None:
        """What goes to the market of a close of a part the book did not execute in full: what is missing of the part,
        rounded down to the step of the exchange, or the whole position when what it would leave is worth less than the
        exchange minimum; nothing when that is worth less than the minimum (Bug 869, ADR
        chiusura-parziale-a-limite-seguita-per-la-sola-parte).
        """
        size = self._part_or_whole(min(missing, self.size).quantize(market.size_step, rounding=ROUND_DOWN), market)
        if size <= 0 or market.below_minimum(size):
            return None
        return size

    def takes_part(self, size: Decimal) -> bool:
        """Whether a close of the size leaves a part of the position open."""
        return size < self.size

    def _part_or_whole(self, size: Decimal, market: Market) -> Decimal:
        """The size, or the whole position when what the size leaves is worth less than the exchange minimum."""
        return self.size if market.below_minimum(self.size - size) else size

    def closing_order(self, slippage: Slippage, size: Decimal | None = None) -> MarketOrder:
        """The position closed at the market price, whole unless a smaller size is given: reduce only, so it can never
        open the opposite side. A quota closes with an order on the opposite side, not reduce only, as the net position
        of the account may be smaller than the quota or on the other side (R1.1.10).
        """
        closed = self.size if size is None else size
        if self.quota:
            opposite = self.direction.opposite
            return MarketOrder(self.coin, opposite, closed, slippage, quota_entry_price=self.entry_price)
        return MarketOrder(self.coin, self.direction, closed, slippage, reduce_only=True)
