from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta
from decimal import Decimal

from autotrading.application.sources.errors import SourceUnavailableError, TimeframeNotSupportedError
from autotrading.domain.flows.trial_history import CandleSpan, TrialAssetHistory, TrialCandle, TrialHistory
from autotrading.domain.sources.candle import Candle
from autotrading.domain.sources.market_snapshot import MarketSnapshot
from autotrading.domain.sources.price_forecast import PricePoint
from autotrading.domain.sources.source_adapter_declaration import SourceAdapterDeclaration
from autotrading.domain.sources.timeframe import LONG_TIMEFRAME, Timeframe

SPANS = frozendict({span.duration // timedelta(minutes=1): span for span in CandleSpan})
# The candles of the long timeframe are made of the hourly ones.
LONG_SPAN = timedelta(minutes=LONG_TIMEFRAME.minutes)
TIMEFRAMES = tuple(sorted((*SPANS, LONG_TIMEFRAME.minutes)))
PAST_MARKET = "storico del mercato della prova"


class ProcessMemoryTrialMarketDataAdapter:
    """The past market of a trial as the indicators read it at the instant of the clock given: only the candles closed
    by then exist (R4.2.2).
    """

    def __init__(
        self, history: TrialHistory, clock: Callable[[], datetime], declaration: SourceAdapterDeclaration
    ) -> None:
        self._history = history
        self._clock = clock
        self._declaration = declaration

    def declaration(self) -> SourceAdapterDeclaration:
        return self._declaration

    def indicators_declaration(self) -> SourceAdapterDeclaration:
        return self._declaration

    def timeframes(self) -> Sequence[Timeframe]:
        return tuple(Timeframe(minutes) for minutes in TIMEFRAMES)

    def candles(self, asset: str, timeframe: Timeframe, count: int, now: datetime) -> Sequence[Candle]:
        if timeframe.minutes not in TIMEFRAMES:
            raise TimeframeNotSupportedError(timeframe.minutes)
        at = min(now, self._clock())
        span = SPANS.get(timeframe.minutes)
        if span is None:
            blocks = self._asset(asset).closed_blocks(LONG_SPAN, at)
            return tuple(_candle_of(each, LONG_SPAN) for each in blocks[-count:])
        closed = self._asset(asset).closed(span, at)
        return tuple(_candle_of(each, span.duration) for each in closed[-count:])

    def history(self, asset: str, days: int, now: datetime) -> Sequence[PricePoint]:
        """The closes of the hourly candles of the last days, closed by the instant."""
        return self._closes(asset, CandleSpan.HOUR, days, now)

    def daily_history(self, asset: str, days: int, now: datetime) -> Sequence[PricePoint]:
        return self._closes(asset, CandleSpan.DAY, days, now)

    def current_price(self, asset: str) -> Decimal:
        return self.snapshot(asset).price

    def snapshots(self) -> Mapping[str, MarketSnapshot]:
        return frozendict({asset: self.snapshot(asset) for asset in self._history.assets})

    def snapshot(self, asset: str) -> MarketSnapshot:
        """The price is the close of the last hour closed; the past has no open interest."""
        known = self._asset(asset)
        now = self._clock()
        price = known.last_close(now)
        if price is None:
            raise SourceUnavailableError(PAST_MARKET)
        return MarketSnapshot(price, price, price * 0, known.last_funding_rate(now))

    def _closes(self, asset: str, span: CandleSpan, days: int, now: datetime) -> tuple[PricePoint, ...]:
        at = min(now, self._clock())
        since = at - timedelta(days=days)
        closed = self._asset(asset).closed(span, at)
        return tuple(
            PricePoint(candle.opened_at + span.duration, candle.close) for candle in closed if candle.opened_at >= since
        )

    def _asset(self, asset: str) -> TrialAssetHistory:
        known = self._history.of(asset)
        if known is None:
            raise SourceUnavailableError(PAST_MARKET)
        return known


def _candle_of(candle: TrialCandle, length: timedelta) -> Candle:
    return Candle(candle.opened_at + length, candle.close, candle.volume, candle.high, candle.low)


class ProcessMemoryTrialReadsAdapter:
    """The readings of a past market already in memory: asked one after the other, no thread to wait for."""

    def read_all[R](self, reads: Mapping[str, Callable[[], R]]) -> dict[str, R]:
        return {name: read() for name, read in reads.items()}
