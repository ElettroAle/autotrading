"""The past market of the trials as a test decides it: hourly candles it names over a flat default, daily candles,
funding rates and rules of the assets.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal

from autotrading.application.flows.errors import TrialHistoryUnavailableError
from autotrading.domain.flows.trial_history import CandleSpan, TrialAssetRules, TrialCandle, TrialFunding

RULES = TrialAssetRules(5, 50, Decimal(10), Decimal("0.00045"), Decimal("0.00015"), 5, 1)


def candle(
    opened_at: datetime, price: str, *, high: str | None = None, low: str | None = None, close: str | None = None
) -> TrialCandle:
    """A candle flat at a price, unless the test names its high, low or close."""
    opening = Decimal(price)
    closing = opening if close is None else Decimal(close)
    return TrialCandle(
        opened_at,
        opening,
        max(opening, closing) if high is None else Decimal(high),
        min(opening, closing) if low is None else Decimal(low),
        closing,
        Decimal(1000),
    )


@dataclass
class FakeTrialMarketHistoryAdapter:
    # The price of each asset at an instant: flat unless a test moves it.
    prices: dict[str, Decimal] = field(default_factory=lambda: {"BTC": Decimal(60000), "ETH": Decimal(3000)})
    # How much the price of an asset grows at every hour from its first candle, to give it a trend.
    drift: dict[str, Decimal] = field(default_factory=dict)
    named: dict[tuple[str, datetime], TrialCandle] = field(default_factory=dict)
    # The volume of the candles of an asset from an instant on, over the default one.
    volumes: dict[str, tuple[datetime, Decimal]] = field(default_factory=dict)
    rates: dict[str, Decimal] = field(default_factory=dict)
    # The day each asset appears; from the beginning unless a test says otherwise.
    listed: dict[str, datetime] = field(default_factory=dict)
    unavailable: bool = False
    asked: list[tuple[str, str]] = field(default_factory=list)

    def rules(self) -> Mapping[str, TrialAssetRules]:
        self._answering()
        return {asset: RULES for asset in self.prices}

    def candles(self, asset: str, span: CandleSpan, since: datetime, until: datetime) -> tuple[TrialCandle, ...]:
        self._answering()
        self.asked.append((asset, span.value))
        start = max(since, self.listed.get(asset, since))
        opened = _ceiling(start, span.duration)
        candles = []
        while opened + span.duration <= until:
            candles.append(self._candle(asset, span, opened, since))
            opened += span.duration
        return tuple(candles)

    def funding(self, asset: str, since: datetime, until: datetime) -> tuple[TrialFunding, ...]:
        self._answering()
        rate = self.rates.get(asset)
        if rate is None:
            return ()
        paid = _ceiling(since, timedelta(hours=1))
        rates = []
        while paid <= until:
            rates.append(TrialFunding(paid, rate))
            paid += timedelta(hours=1)
        return tuple(rates)

    def _candle(self, asset: str, span: CandleSpan, opened: datetime, since: datetime) -> TrialCandle:
        named = self.named.get((asset, opened))
        if named is not None and span is CandleSpan.HOUR:
            return named
        hours = Decimal((opened - since) // timedelta(hours=1))
        price = self.prices[asset] + self.drift.get(asset, Decimal(0)) * hours
        since_volume, raised = self.volumes.get(asset, (opened, Decimal(1000)))
        volume = raised if opened >= since_volume else Decimal(1000)
        return TrialCandle(opened, price, price, price, price, volume)

    def _answering(self) -> None:
        if self.unavailable:
            reason = "mercato finto fermo"
            raise TrialHistoryUnavailableError(reason)


def _ceiling(instant: datetime, step: timedelta) -> datetime:
    anchor = instant.replace(hour=0, minute=0, second=0, microsecond=0)
    steps = (instant - anchor + step - timedelta.resolution) // step
    return anchor + steps * step
