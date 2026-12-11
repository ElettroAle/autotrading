from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from autotrading.domain.orders.errors import InvalidTradedRangeError


@dataclass(frozen=True, slots=True)
class TradedSpan:
    """The lowest and the highest price an asset really traded at over a whole stretch of time, from its start on."""

    starts_at: datetime
    low: Decimal
    high: Decimal

    def __post_init__(self) -> None:
        if self.low <= 0 or self.high < self.low:
            raise InvalidTradedRangeError


@dataclass(frozen=True, slots=True)
class TradedRange:
    """What an asset really traded at from an instant on, one whole stretch of time after the other, and the instant up
    to which the reading is complete (R6.3.4, ADR ordini-a-limite-del-simulato-eseguiti-sugli-scambi-reali).
    """

    spans: tuple[TradedSpan, ...]
    until: datetime

    def went_beyond(self, price: Decimal, *, is_buy: bool, since: datetime) -> bool:
        """Whether a trade of the stretches that start at the instant or after it went beyond the price of an order
        waiting on the book: below it for a buy, above it for a sell. A trade exactly at the price is not enough: on
        the real market the order would be queued behind the others.
        """
        counted = [span for span in self.spans if span.starts_at >= since]
        if is_buy:
            return any(span.low < price for span in counted)
        return any(span.high > price for span in counted)
