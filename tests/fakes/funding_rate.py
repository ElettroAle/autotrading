from datetime import datetime
from decimal import Decimal

from autotrading.application.orders.errors import ExchangeRejectedOrderError, OrderExchangeUnavailableError
from autotrading.domain.orders.funding_rate import HourlyFundingRate

UNKNOWN_ASSET = "Unknown asset"


class FakeFundingRateAdapter:
    """The funding rates the real market published for each asset, one per hour at its instant, read as the real market
    gives them: those of the interval asked, the oldest first.
    """

    def __init__(self) -> None:
        self.rates: dict[str, list[HourlyFundingRate]] = {}
        # The assets whose rates cannot be read now, and those the market does not trade.
        self.unreadable: set[str] = set()
        self.unlisted: set[str] = set()
        # Every reading asked: the asset and the interval it was asked for.
        self.readings: list[tuple[str, datetime, datetime]] = []

    def publish(self, coin: str, paid_at: datetime, rate: Decimal) -> None:
        self.rates.setdefault(coin, []).append(HourlyFundingRate(paid_at, rate))

    def hourly_rates(self, coin: str, since: datetime, until: datetime) -> tuple[HourlyFundingRate, ...]:
        self.readings.append((coin, since, until))
        if coin in self.unreadable:
            raise OrderExchangeUnavailableError
        if coin in self.unlisted:
            raise ExchangeRejectedOrderError(UNKNOWN_ASSET)
        published = (rate for rate in self.rates.get(coin, []) if since <= rate.paid_at <= until)
        return tuple(sorted(published, key=lambda rate: rate.paid_at))
