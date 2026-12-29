"""The use cases of the classic strategies: the catalog, the preview of the form and the sources a strategy activates
(R7.1.1, ADR tipo-di-strategia-e-forza-relativa-deterministica).
"""

from collections.abc import Sequence
from decimal import Decimal

import pytest

from autotrading.application.flows.errors import InvalidFlowSettingError
from autotrading.application.flows.list_classic_strategies import ListClassicStrategiesUseCase
from autotrading.application.flows.ports import AdapterRequest
from autotrading.application.flows.preview_classic_strategy import (
    ParameterRefusal,
    PreviewClassicStrategyCommand,
    PreviewClassicStrategyUseCase,
)
from autotrading.application.flows.select_strategy_sources import SelectStrategySourcesUseCase
from autotrading.domain.flows.classic_strategy import DailyVolatility, PriceChange, StrategySource
from autotrading.domain.flows.classic_strategy_setup import ExposureCaps
from autotrading.domain.flows.selections import AdapterSelection, SourceSelection
from autotrading.domain.sources.long_trend import TREND_DAYS, VOLATILITY_DAYS
from autotrading.domain.sources.regime_data import CHANGE_HOURS
from autotrading.domain.sources.timeframe_series import LONG_SERIES, SHORT_SERIES
from tests.fakes.strategy_sources import FakeStrategySourcesAdapter
from tests.support.source_selections import platform_sources

RELATIVE_STRENGTH = "forza_relativa"
# A classic strategy reads nothing on the two timeframes (ADR flussi-classici-senza-le-serie-dei-timeframe).
NO_TIMEFRAME_SERIES = {SHORT_SERIES.key: 0, LONG_SERIES.key: 0}


class RecordingSettings:
    """The source settings that select what they receive, keeping each request."""

    def __init__(self) -> None:
        self.requests: list[tuple[str, tuple[AdapterRequest, ...]]] = []

    def execute(self, source: str, adapters: Sequence[AdapterRequest]) -> SourceSelection:
        self.requests.append((source, tuple(adapters)))
        return SourceSelection(
            source, tuple(AdapterSelection(each.name, 5, dict(each.parameters)) for each in adapters)
        )


def test_the_catalog_lists_the_two_strategies() -> None:
    assert [strategy.key for strategy in ListClassicStrategiesUseCase().execute()] == [
        RELATIVE_STRENGTH,
        "bassa_volatilita",
    ]


class TestSelectStrategySources:
    def test_asks_the_first_adapter_of_the_source_for_the_change_in_hours(self) -> None:
        settings = RecordingSettings()

        selected = SelectStrategySourcesUseCase(platform_sources(), settings).execute(
            (StrategySource("indicatori", PriceChange(336)),)
        )

        offered = platform_sources().execute().find("indicatori").adapters[0].name
        assert settings.requests == [
            ("indicatori", (AdapterRequest(offered, None, {CHANGE_HOURS.key: (336,), **NO_TIMEFRAME_SERIES}),))
        ]
        assert [source.name for source in selected] == ["indicatori"]

    def test_asks_the_days_of_the_volatility(self) -> None:
        settings = RecordingSettings()

        SelectStrategySourcesUseCase(platform_sources(), settings).execute(
            (StrategySource("indicatori", DailyVolatility(30)),)
        )

        offered = platform_sources().execute().find("indicatori").adapters[0].name
        assert settings.requests == [
            ("indicatori", (AdapterRequest(offered, None, {VOLATILITY_DAYS.key: (30,), **NO_TIMEFRAME_SERIES}),))
        ]

    def test_asks_the_change_in_days_beyond_the_hours(self) -> None:
        settings = RecordingSettings()

        SelectStrategySourcesUseCase(platform_sources(), settings).execute(
            (StrategySource("indicatori", PriceChange(2160)),)
        )

        assert settings.requests[0][1][0].parameters == {TREND_DAYS.key: (90,), **NO_TIMEFRAME_SERIES}

    def test_refuses_a_source_the_catalog_does_not_offer(self) -> None:
        with pytest.raises(InvalidFlowSettingError, match="fonte non disponibile: oroscopo"):
            SelectStrategySourcesUseCase(platform_sources(), RecordingSettings()).execute(
                (StrategySource("oroscopo", PriceChange(336)),)
            )


class TestPreviewClassicStrategy:
    preview = PreviewClassicStrategyUseCase(FakeStrategySourcesAdapter())

    def test_sums_up_warns_and_lists_the_sources(self) -> None:
        command = PreviewClassicStrategyCommand(
            RELATIVE_STRENGTH, {"forti": "2", "deboli": "2"}, None, 3, ExposureCaps(Decimal(5)), 10, 60
        )

        preview = self.preview.execute(command)

        assert preview.summary is not None
        assert preview.summary.startswith("Ogni ora mette in classifica i 10 asset")
        assert preview.refusals == ()
        assert len(preview.warnings) == 1
        assert [source.name for source in preview.sources] == ["indicatori"]

    def test_gives_the_refusals_alone(self) -> None:
        command = PreviewClassicStrategyCommand(RELATIVE_STRENGTH, {"forti": "50", "leva": "9"}, max_leverage=3)

        preview = self.preview.execute(command)

        assert (preview.summary, preview.warnings, preview.sources) == (None, (), ())
        assert preview.refusals == (
            ParameterRefusal("forti", "da 0 a 20"),
            ParameterRefusal("leva", "da 1 a 3"),
        )

    def test_without_a_maximum_leverage_the_leverage_is_not_refused(self) -> None:
        preview = self.preview.execute(PreviewClassicStrategyCommand(RELATIVE_STRENGTH, {"leva": "9"}, assets=10))

        assert preview.refusals == ()
