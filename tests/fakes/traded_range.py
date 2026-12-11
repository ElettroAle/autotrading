from datetime import datetime, timedelta
from decimal import Decimal

from autotrading.application.orders.errors import ExchangeRejectedOrderError, OrderExchangeUnavailableError
from autotrading.domain.orders.traded_range import TradedRange, TradedSpan

MINUTE = timedelta(minutes=1)
UNKNOWN_ASSET = "Unknown asset"


def minute_of(instant: datetime) -> datetime:
    return instant.replace(second=0, microsecond=0)


class FakeTradedRangeAdapter:
    """The real trades of each asset, one by one at their instant, read as the real market gives them: by whole minutes,
    the lowest and the highest price of each.
    """

    def __init__(self) -> None:
        self.trades: dict[str, list[tuple[datetime, Decimal]]] = {}
        # The assets whose trades cannot be read now, and those the market does not trade.
        self.unreadable: set[str] = set()
        self.unlisted: set[str] = set()
        # Every reading asked: the asset and the instant it was asked from.
        self.readings: list[tuple[str, datetime]] = []

    def trade(self, coin: str, at: datetime, price: Decimal) -> None:
        self.trades.setdefault(coin, []).append((at, price))

    def traded_range(self, coin: str, since: datetime, now: datetime) -> TradedRange:
        self.readings.append((coin, since))
        if coin in self.unreadable:
            raise OrderExchangeUnavailableError
        if coin in self.unlisted:
            raise ExchangeRejectedOrderError(UNKNOWN_ASSET)
        prices: dict[datetime, list[Decimal]] = {}
        for at, price in self.trades.get(coin, []):
            minute = minute_of(at)
            if minute >= since and minute + MINUTE <= now:
                prices.setdefault(minute, []).append(price)
        spans = tuple(TradedSpan(minute, min(traded), max(traded)) for minute, traded in sorted(prices.items()))
        return TradedRange(spans, max((span.starts_at + MINUTE for span in spans), default=since))
