from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from decimal import Context, Decimal

from autotrading.application.sources.errors import AssetRequiredError
from autotrading.application.sources.ports import MarketDataPort, ParallelReadsPort, SourceRequest
from autotrading.domain.sources.candle import Candle
from autotrading.domain.sources.computed_values import ComputedValues
from autotrading.domain.sources.extended_indicators import ExtendedIndicatorChoice
from autotrading.domain.sources.indicator_series import IndicatorChoice, Series
from autotrading.domain.sources.long_trend import LongTrendChoice, daily_timeframe_of
from autotrading.domain.sources.market_snapshot import MarketSnapshot
from autotrading.domain.sources.regime_data import RegimeChoice, hourly_timeframe_of
from autotrading.domain.sources.source_sample import SourceValue
from autotrading.domain.sources.timeframe import LONG_TIMEFRAME, Timeframe, short_timeframe_of

# Enough digits for any price, few enough not to spend the tokens of the agent on noise.
SIGNIFICANT_DIGITS = Context(prec=8)
# The names of the readings of an asset in their group, in the order they are asked.
SHORT, LONG, DAILY, HOURLY, SNAPSHOT = "short", "long", "daily", "hourly", "snapshot"

# The readings of an asset by their names: the candles of a series, or the current values.
type _MarketReads = dict[str, Callable[[], Sequence[Candle] | MarketSnapshot]]


class ReadIndicatorsUseCase:
    """Prices and technical indicators of the asset on the timeframe of the cycle and on 4 hours (R1.3.3, ADR 0057),
    with the extended indicators the flow chose, on the 4-hour candles (R5.1.4, ADR indicatori-estesi-nel-domain),
    and the trend over several days on the daily candles, read only if the flow chose some (R5.1.6). Periods, windows
    and days are the lists of the flow; the values the history cannot give are declared among the missing data (ADR
    parametri-delle-fonti-come-liste-libere). The regime data the adapter of the market declares add the extremes and
    the changes over hours, on the hourly candles read only if the flow chose some, and the series of the closes of
    the two timeframes (R5.5.4, ADR dati-di-regime-nella-fonte-indicatori).

    The indicators read closed candles only; the data refers to the close of the last short candle. The candles of
    every series the flow chose and the current values are asked together, in one group (ADR
    letture-di-mercato-di-un-asset-in-parallelo).
    """

    def __init__(self, market: MarketDataPort, reads: ParallelReadsPort, cycle_minutes: int) -> None:
        self._market = market
        self._reads = reads
        self._short = short_timeframe_of(cycle_minutes, market.timeframes())

    def execute(self, command: SourceRequest) -> tuple[SourceValue]:
        if command.asset is None:
            raise AssetRequiredError
        asset, now = command.asset, command.now
        indicators = IndicatorChoice.of(command.settings)
        extended = ExtendedIndicatorChoice.of(command.settings)
        trend = LongTrendChoice.of(command.settings)
        regime = RegimeChoice.of(command.settings)
        long_candles = extended.long_candles(indicators.candles)
        candles, snapshot = self._read_together(
            {
                SHORT: lambda: self._market.candles(asset, self._short, indicators.candles, now),
                LONG: lambda: self._market.candles(asset, LONG_TIMEFRAME, long_candles, now),
                **self._daily_read(asset, trend, now),
                **self._hourly_read(asset, regime, now),
                SNAPSHOT: lambda: self._market.snapshot(asset),
            }
        )
        short, long = candles[SHORT], candles[LONG]
        short_series, short_computed = indicators.values(short)
        long_series, long_computed = indicators.values(long)
        computed = (
            short_computed.prefixed("breve.")
            | (long_computed | extended.values(long)).prefixed("lungo.")
            | _computed_on(candles, DAILY, trend.values)
            | _computed_on(candles, HOURLY, lambda hourly: regime.hourly_values(hourly, snapshot.price))
        )
        values = {
            "prezzo": text_of(snapshot.price),
            "mid_price": text_of(snapshot.mid),
            "open_interest": text_of(snapshot.open_interest),
            "funding_rate": text_of(snapshot.funding_rate),
            **_timeframe_values("breve", self._short, short_series),
            **_timeframe_values("lungo", LONG_TIMEFRAME, long_series),
            **_series_values("breve", regime.closes(short, indicators.length)),
            **_series_values("lungo", regime.closes(long, indicators.length)),
            **texts_of(computed),
        }
        return (SourceValue(short[-1].closed_at, values),)

    def _daily_read(self, asset: str, trend: LongTrendChoice, now: datetime) -> _MarketReads:
        if not trend.active:
            return {}
        daily = daily_timeframe_of(self._market.timeframes())
        return {DAILY: lambda: self._market.candles(asset, daily, trend.daily_candles, now)}

    def _hourly_read(self, asset: str, regime: RegimeChoice, now: datetime) -> _MarketReads:
        if not regime.reads_hourly_candles:
            return {}
        hourly = hourly_timeframe_of(self._market.timeframes())
        return {HOURLY: lambda: self._market.candles(asset, hourly, regime.hourly_candles, now)}

    def _read_together(self, reads: _MarketReads) -> tuple[dict[str, Sequence[Candle]], MarketSnapshot]:
        """The candles of every series the flow chose and the current values, asked in one group."""
        answers = self._reads.read_all(reads)
        candles = {name: answer for name, answer in answers.items() if not isinstance(answer, MarketSnapshot)}
        [snapshot] = [answer for answer in answers.values() if isinstance(answer, MarketSnapshot)]
        return candles, snapshot


def _computed_on(
    candles: Mapping[str, Sequence[Candle]], name: str, values: Callable[[Sequence[Candle]], ComputedValues]
) -> ComputedValues:
    """The values of a series the flow chose; none when its candles were not read."""
    if name not in candles:
        return ComputedValues()
    return values(candles[name])


def text_of(value: Decimal) -> str:
    return format(SIGNIFICANT_DIGITS.plus(value).normalize(SIGNIFICANT_DIGITS), "f")


def texts_of(computed: ComputedValues) -> dict[str, str]:
    """The values as the agent reads them, then the note of those that are missing."""
    return {**_texts(computed.values), **computed.missing_note()}


def _texts(values: Mapping[str, Decimal | str]) -> dict[str, str]:
    return {name: text_of(value) if isinstance(value, Decimal) else value for name, value in values.items()}


def _timeframe_values(prefix: str, timeframe: Timeframe, series: Series) -> dict[str, str]:
    values = {f"{prefix}.timeframe": timeframe.label}
    for name, points in series.items():
        values[f"{prefix}.{name}"] = text_of(points[-1])
    return values | _series_values(prefix, series)


def _series_values(prefix: str, series: Series) -> dict[str, str]:
    """Every series of a timeframe as an array the agent reads, oldest first."""
    return {
        f"{prefix}.{name}.serie": "[" + ", ".join(text_of(point) for point in points) + "]"
        for name, points in series.items()
    }
