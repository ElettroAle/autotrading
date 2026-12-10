from dataclasses import dataclass
from decimal import Decimal
from itertools import pairwise

from autotrading.domain.orders.errors import InvalidMarketDepthError
from autotrading.domain.orders.slippage import Slippage

ZERO = Decimal(0)
ONE = Decimal(1)
NOT_POSITIVE = "prezzo e quantità di un livello devono essere positivi"
NOT_FROM_BEST = "i livelli non vanno dal migliore in poi"


@dataclass(frozen=True, slots=True)
class DepthLevel:
    """A price of the order book and the size waiting at it."""

    price: Decimal
    size: Decimal

    def __post_init__(self) -> None:
        if self.price <= 0 or self.size <= 0:
            raise InvalidMarketDepthError(NOT_POSITIVE)


@dataclass(frozen=True, slots=True)
class MarketDepth:
    """The order book of an asset as it was read: the levels that buy and the levels that sell, from the best on
    (R6.3.3).
    """

    bids: tuple[DepthLevel, ...]
    asks: tuple[DepthLevel, ...]

    def __post_init__(self) -> None:
        falling = all(worse.price <= better.price for better, worse in pairwise(self.bids))
        rising = all(worse.price >= better.price for better, worse in pairwise(self.asks))
        if not (falling and rising):
            raise InvalidMarketDepthError(NOT_FROM_BEST)

    def average_price(self, *, is_buy: bool, size: Decimal, beyond: Slippage) -> Decimal | None:
        """The average price of the levels an order of the size would take, the asks for a buy and the bids for a sell.

        What the levels do not hold executes at the last of them, moved against the order by the slippage given. A side
        without levels gives no price.
        """
        levels = self.asks if is_buy else self.bids
        if not levels:
            return None
        value, left = ZERO, size
        for level in levels:
            taken = min(left, level.size)
            value += taken * level.price
            left -= taken
        away = ONE + beyond.fraction if is_buy else ONE - beyond.fraction
        return (value + left * levels[-1].price * away) / size
