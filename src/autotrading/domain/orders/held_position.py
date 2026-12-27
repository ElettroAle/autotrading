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

    def closing_size(self, fraction: Decimal, market: Market) -> Decimal:
        """The size a close of the fraction of the position takes, rounded down to the step of the exchange: the whole
        size when what would be left is worth less than the exchange minimum; a part worth less than it is refused
        (R5.4.1, ADR chiusura-parziale-in-percentuale).
        """
        if fraction >= 1:
            return self.size
        size = (self.size * fraction).quantize(market.size_step, rounding=ROUND_DOWN)
        if market.below_minimum(self.size - size):
            return self.size
        if size <= 0:
            raise OrderSizeBelowStepError(self.coin, market.size_step)
        if market.below_minimum(size):
            raise ClosingBelowMinimumError(self.coin, market.min_order_value)
        return size

    def closing_order(self, slippage: Slippage, size: Decimal | None = None) -> MarketOrder:
        """The position closed at the market price, whole unless a smaller size is given: reduce only, so it can never
        open the opposite side.
        """
        return MarketOrder(self.coin, self.direction, self.size if size is None else size, slippage, reduce_only=True)
