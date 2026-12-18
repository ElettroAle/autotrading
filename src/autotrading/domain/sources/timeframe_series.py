"""The series of the two timeframes of the indicators, each switched off by a parameter the adapter of the market
declares for them, as the series of the closes (R5.5.8): a timeframe switched off is not read and gives the agent no
value, and the data refers to the last candle of the first series that was read (ADR
serie-di-un-timeframe-disattivabili-nella-fonte-indicatori).
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Self

from autotrading.domain.sources.candle import Candle
from autotrading.domain.sources.source_parameter import SourceParameter, SourceParameterValue


def _switch(key: str, timeframe: str, also_lost: str = "") -> SourceParameter:
    return SourceParameter(
        key,
        key,
        1,
        0,
        1,
        range_reason=f"{key} vale 0 oppure 1",
        description=(
            f"Con 0 le candele del timeframe {timeframe} non si leggono e l'agente non riceve alcun valore di quel "
            f"timeframe: serie, ultimi valori e chiusure{also_lost}. Tendenza su più giorni, dati di regime a ore e "
            "valori correnti restano. 0 oppure 1. Predefinito: 1."
        ),
    )


SHORT_SERIES = _switch("serie_breve", "breve")
LONG_SERIES = _switch("serie_lungo", "lungo", ", e nemmeno Fibonacci, Gann e ciclo anche se hanno finestre scelte")
TIMEFRAME_SERIES_PARAMETERS = (SHORT_SERIES, LONG_SERIES)


@dataclass(frozen=True, slots=True)
class TimeframeSeriesChoice:
    """Which of the two timeframes the flow left on: both, when it says nothing."""

    short: bool
    long: bool

    @classmethod
    def of(cls, settings: Mapping[str, SourceParameterValue]) -> Self:
        return cls(SHORT_SERIES.value_in(settings) == 1, LONG_SERIES.value_in(settings) == 1)


def reference_instant_of(series_read: Iterable[Sequence[Candle]], collected_at: datetime) -> datetime:
    """The close of the last candle of the first series that has one, in the order given; the instant of the
    collection when no candle was read.
    """
    for candles in series_read:
        if candles:
            return candles[-1].closed_at
    return collected_at
