from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from autotrading.domain.sources.candle import Candle
from autotrading.domain.sources.errors import SourceParameterOutOfRangeError
from autotrading.domain.sources.indicators import INDICATORS
from autotrading.domain.sources.regime_data import REGIME_PARAMETERS
from autotrading.domain.sources.source_parameter import SourceParameter, SourceParameterValue
from autotrading.domain.sources.timeframe_series import (
    LONG_SERIES,
    SHORT_SERIES,
    TIMEFRAME_SERIES_PARAMETERS,
    TimeframeSeriesChoice,
    reference_instant_of,
)

COLLECTED_AT = datetime(2026, 12, 10, 10, 7, tzinfo=UTC)
LAST_CLOSE = datetime(2026, 12, 10, 10, tzinfo=UTC)


def candles_closing_at(last_close: datetime, count: int = 3) -> list[Candle]:
    return [
        Candle(last_close - timedelta(hours=count - 1 - index), Decimal(100), Decimal(1), Decimal(101), Decimal(99))
        for index in range(count)
    ]


# The parameters


def test_the_two_series_are_switches_on_by_default() -> None:
    switches = [(p.key, p.label, p.default, p.minimum, p.maximum) for p in TIMEFRAME_SERIES_PARAMETERS]

    assert switches == [("serie_breve", "serie_breve", 1, 0, 1), ("serie_lungo", "serie_lungo", 1, 0, 1)]


def test_the_switches_are_declared_by_the_adapter_of_the_market_as_the_series_of_the_closes() -> None:
    assert REGIME_PARAMETERS[-2:] == TIMEFRAME_SERIES_PARAMETERS
    assert not set(TIMEFRAME_SERIES_PARAMETERS) & set(INDICATORS.parameters)


@pytest.mark.parametrize("switch", TIMEFRAME_SERIES_PARAMETERS)
@pytest.mark.parametrize("value", [-1, 2])
def test_a_switch_refuses_any_other_value_with_the_words_of_the_requirement(
    switch: SourceParameter, value: int
) -> None:
    with pytest.raises(SourceParameterOutOfRangeError) as refusal:
        switch.accepted(value)

    assert str(refusal.value) == f"{switch.key} vale 0 oppure 1"


def test_each_description_says_what_the_agent_no_longer_receives_and_the_default() -> None:
    assert "timeframe breve" in SHORT_SERIES.description
    assert "timeframe lungo" in LONG_SERIES.description
    assert "Fibonacci, Gann e ciclo" in LONG_SERIES.description
    assert "Fibonacci" not in SHORT_SERIES.description
    assert all(switch.description.endswith("0 oppure 1. Predefinito: 1.") for switch in TIMEFRAME_SERIES_PARAMETERS)


# The choice of the flow


@pytest.mark.parametrize(
    ("settings", "choice"),
    [
        ({}, TimeframeSeriesChoice(short=True, long=True)),
        ({"serie_breve": 0}, TimeframeSeriesChoice(short=False, long=True)),
        ({"serie_lungo": 0}, TimeframeSeriesChoice(short=True, long=False)),
        ({"serie_breve": 0, "serie_lungo": 0}, TimeframeSeriesChoice(short=False, long=False)),
        ({"serie_breve": 1, "serie_lungo": 1}, TimeframeSeriesChoice(short=True, long=True)),
    ],
)
def test_a_flow_that_says_nothing_keeps_both_series(
    settings: dict[str, SourceParameterValue], choice: TimeframeSeriesChoice
) -> None:
    assert TimeframeSeriesChoice.of(settings) == choice


def test_a_setting_that_is_not_a_switch_is_refused() -> None:
    with pytest.raises(SourceParameterOutOfRangeError, match=r"^serie_lungo vale 0 oppure 1$"):
        TimeframeSeriesChoice.of({"serie_lungo": 2})


# The reference instant


def test_the_data_refers_to_the_last_candle_of_the_first_series_read() -> None:
    first, second = candles_closing_at(LAST_CLOSE), candles_closing_at(LAST_CLOSE - timedelta(hours=4))

    assert reference_instant_of([first, second], COLLECTED_AT) == LAST_CLOSE
    assert reference_instant_of([second, first], COLLECTED_AT) == LAST_CLOSE - timedelta(hours=4)


def test_a_series_without_candles_leaves_the_instant_to_the_next_one() -> None:
    assert reference_instant_of([[], candles_closing_at(LAST_CLOSE)], COLLECTED_AT) == LAST_CLOSE


def test_without_any_candle_the_data_refers_to_the_instant_of_the_collection() -> None:
    assert reference_instant_of([], COLLECTED_AT) == COLLECTED_AT
    assert reference_instant_of([[]], COLLECTED_AT) == COLLECTED_AT
