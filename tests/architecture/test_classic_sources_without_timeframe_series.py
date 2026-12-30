"""ADR-flussi-classici-senza-le-serie-dei-timeframe: the selection of the sources of a strategy asks the series of the
short and of the long timeframe off, whatever the strategy reads, for every strategy of the catalog.
"""

from collections.abc import Sequence

import pytest

from autotrading.application.flows.select_strategy_sources import SelectStrategySourcesUseCase
from autotrading.domain.flows.classic_strategy import (
    ClassicStrategy,
    DailyVolatility,
    PriceChange,
    StrategyReading,
    StrategySource,
)
from autotrading.domain.flows.strategy_catalog import CLASSIC_STRATEGIES
from autotrading.domain.sources.timeframe_series import TimeframeSeriesChoice
from tests.support.classic_strategy_flows import CatalogSettings
from tests.support.source_selections import platform_sources

NEITHER = TimeframeSeriesChoice(short=False, long=False)


def series_of(sources: Sequence[StrategySource]) -> list[TimeframeSeriesChoice]:
    """The series each adapter of the sources selected for the strategy is left to read."""
    catalog = platform_sources()
    selected = SelectStrategySourcesUseCase(catalog, CatalogSettings(catalog)).execute(sources)
    return [TimeframeSeriesChoice.of(adapter.parameters) for source in selected for adapter in source.adapters]


@pytest.mark.parametrize("strategy", CLASSIC_STRATEGIES, ids=lambda strategy: strategy.key)
def test_adr_flussi_classici_senza_le_serie_dei_timeframe_every_strategy_reads_neither_series(
    strategy: ClassicStrategy,
) -> None:
    read = series_of(strategy.sources(strategy.defaults))

    assert read
    assert set(read) == {NEITHER}


@pytest.mark.parametrize("reading", [PriceChange(336), PriceChange(2160), DailyVolatility(30)], ids=repr)
def test_adr_flussi_classici_senza_le_serie_dei_timeframe_every_reading_leaves_both_series_off(
    reading: StrategyReading,
) -> None:
    assert series_of((StrategySource("indicatori", reading),)) == [NEITHER]
