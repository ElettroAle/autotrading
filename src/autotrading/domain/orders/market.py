from dataclasses import dataclass
from decimal import ROUND_DOWN, ROUND_HALF_UP, ROUND_UP, Decimal

from autotrading.domain.orders.errors import (
    InvalidLeverageError,
    InvalidMarketError,
    LeverageAboveMaximumError,
    NoLimitPriceError,
    OrderSizeBelowStepError,
)
from autotrading.domain.orders.market_depth import MarketDepth


@dataclass(frozen=True, slots=True)
class Market:
    """What the exchange admits for an asset, and its current price: the rules an order must respect."""

    coin: str
    max_leverage: int
    size_decimals: int
    mid_price: Decimal
    min_order_value: Decimal
    # What a price admits, when the exchange limits it: so many significant figures, though a whole price keeps every
    # digit, and at most so many decimals (R3.1.2).
    price_significant_figures: int | None = None
    price_decimals: int | None = None
    # The share of the value of an order taken by the exchange at the market price (R6.3.2); none when unknown.
    taker_fee_rate: Decimal = Decimal(0)
    # The order book, only on a market read to send an order at the market price (R6.3.3).
    depth: MarketDepth | None = None
    # The share of the value of an order taken by the exchange when it waits on the book and adds liquidity (R6.3.4).
    maker_fee_rate: Decimal = Decimal(0)
    # True when the exchange admits no margin in common on the asset (R6.3.6).
    isolated_only: bool = False

    def __post_init__(self) -> None:
        if (
            self.max_leverage < 1
            or self.size_decimals < 0
            or self.mid_price <= 0
            or self.min_order_value < 0
            or self.taker_fee_rate < 0
            or self.maker_fee_rate < 0
        ):
            raise InvalidMarketError(self.coin)

    @property
    def size_step(self) -> Decimal:
        return Decimal(1).scaleb(-self.size_decimals)

    def require_leverage(self, leverage: int) -> None:
        if leverage < 1:
            raise InvalidLeverageError(leverage)
        if leverage > self.max_leverage:
            raise LeverageAboveMaximumError(self.coin, self.max_leverage)

    def size_for(self, value: Decimal) -> Decimal:
        """The size worth `value` at the current price: what an order at the market price is sized on."""
        return self.size_at(value, self.mid_price)

    def size_at(self, value: Decimal, price: Decimal) -> Decimal:
        """The size worth `value` at the price, rounded down to the step.

        A value that meets the exchange minimum is rounded up instead when rounding down would fall below it: the
        exchange would refuse an order the risk check approved (R1.5.5).
        """
        size = (value / price).quantize(self.size_step, rounding=ROUND_DOWN)
        if value >= self.min_order_value and size * price < self.min_order_value:
            size = (value / price).quantize(self.size_step, rounding=ROUND_UP)
        if size <= 0:
            raise OrderSizeBelowStepError(self.coin, self.size_step)
        return size

    def below_minimum(self, size: Decimal) -> bool:
        """Whether the size is worth less, at the current price, than the least the exchange takes as an order."""
        return size * self.mid_price < self.min_order_value

    def limit_price(self, *, is_buy: bool) -> Decimal:
        """The price an order at limit waits at: the best of its own side of the book, the best bid for a buy and the
        best ask for a sell, as the exchange admits it (R1.5.6).
        """
        best = None if self.depth is None else self.depth.best_price(is_buy=is_buy)
        if best is None:
            raise NoLimitPriceError(self.coin)
        return self.rounded_price(best)

    def rounded_price(self, price: Decimal) -> Decimal:
        """The price to the nearest one the exchange admits for an order at a price: a stop loss, a take profit."""
        admitted = [limit for limit in (self._significant_decimals(price), self.price_decimals) if limit is not None]
        if not admitted:
            return price
        return price.quantize(Decimal(1).scaleb(-max(min(admitted), 0)), rounding=ROUND_HALF_UP)

    def _significant_decimals(self, price: Decimal) -> int | None:
        """The decimals that keep the significant figures: none for a price whose whole part has them all."""
        if self.price_significant_figures is None:
            return None
        return self.price_significant_figures - price.adjusted() - 1
