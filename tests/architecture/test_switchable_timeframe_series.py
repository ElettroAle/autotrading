"""ADR-serie-di-un-timeframe-disattivabili-nella-fonte-indicatori: the candles of the short and of the long timeframe
enter the group of the market readings of an asset only behind the choice of the flow, which lives in the domain of
the sources and reads two parameters of the indicators source, on by default.
"""

import ast
from datetime import UTC, datetime
from pathlib import Path

import pytest

from autotrading.adapters.outbound.hyperliquid.market_data import DECLARATION, INDICATORS_DECLARATION
from autotrading.application.sources import read_indicators
from autotrading.application.sources.ports import SourceRequest
from autotrading.application.sources.read_indicators import LONG, SHORT, ReadIndicatorsUseCase
from autotrading.domain.sources.indicators import INDICATORS
from autotrading.domain.sources.pivots import PIVOTS
from autotrading.domain.sources.timeframe_series import TIMEFRAME_SERIES_PARAMETERS, TimeframeSeriesChoice
from tests.fakes.market_data import FakeMarketDataAdapter
from tests.fakes.parallel_reads import FakeParallelReadsAdapter
from tests.support.architecture import SOURCE_ROOT

READER = Path(str(read_indicators.__file__))
DOMAIN_OF_THE_SOURCES = Path(SOURCE_ROOT) / "domain" / "sources"
DOMAIN_MODULE = "autotrading.domain.sources.timeframe_series"
GATE = "_series_read"
# The name of each reading in the group and the switch of the choice that lets it in.
SWITCH_OF = {"SHORT": "short", "LONG": "long"}
NOW = datetime(2026, 12, 10, 10, 7, tzinfo=UTC)

BOTH_BEHIND_THEIR_SWITCH = """
reads = {
    **_series_read(series.short, SHORT, lambda: self._market.candles(asset)),
    **_series_read(series.long, LONG, lambda: self._market.candles(asset)),
    SNAPSHOT: lambda: self._market.snapshot(asset),
}
"""
SHORT_ALWAYS_READ = """
reads = {
    SHORT: lambda: self._market.candles(asset),
    **_series_read(series.long, LONG, lambda: self._market.candles(asset)),
}
"""
LONG_BEHIND_THE_SWITCH_OF_THE_SHORT = """
reads = {
    **_series_read(series.short, SHORT, lambda: self._market.candles(asset)),
    **_series_read(series.short, LONG, lambda: self._market.candles(asset)),
}
"""
LONG_BEHIND_NO_SWITCH = """
reads = {
    **_series_read(series.short, SHORT, lambda: self._market.candles(asset)),
    **_series_read(True, LONG, lambda: self._market.candles(asset)),
}
"""


def _name_of(node: ast.expr | None) -> str:
    return node.id if isinstance(node, ast.Name) else ""


def _gated_by_its_switch(call: ast.Call) -> bool:
    switch, name = call.args[0], _name_of(call.args[1])
    return isinstance(switch, ast.Attribute) and switch.attr == SWITCH_OF.get(name)


def series_read_without_their_switch(source: str) -> list[str]:
    """The readings of the short and of the long candles that enter a group by themselves, or behind something that is
    not their own switch of the choice of the flow."""
    tree = ast.parse(source)
    always = [
        _name_of(key)
        for node in ast.walk(tree)
        if isinstance(node, ast.Dict)
        for key in node.keys
        if _name_of(key) in SWITCH_OF
    ]
    gates = [node for node in ast.walk(tree) if isinstance(node, ast.Call) and _name_of(node.func) == GATE]
    return sorted([*always, *(_name_of(gate.args[1]) for gate in gates if not _gated_by_its_switch(gate))])


def gated_series(source: str) -> set[str]:
    calls = [node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Call)]
    return {_name_of(call.args[1]) for call in calls if _name_of(call.func) == GATE}


@pytest.mark.parametrize(
    ("source", "found"),
    [
        (BOTH_BEHIND_THEIR_SWITCH, []),
        (SHORT_ALWAYS_READ, ["SHORT"]),
        (LONG_BEHIND_THE_SWITCH_OF_THE_SHORT, ["LONG"]),
        (LONG_BEHIND_NO_SWITCH, ["LONG"]),
    ],
)
def test_adr_serie_di_un_timeframe_disattivabili_a_series_read_without_its_switch_is_found(
    source: str, found: list[str]
) -> None:
    assert series_read_without_their_switch(source) == found


def test_adr_serie_di_un_timeframe_disattivabili_the_reader_reads_each_series_behind_its_switch() -> None:
    source = READER.read_text(encoding="utf-8")

    assert series_read_without_their_switch(source) == []
    assert gated_series(source) == set(SWITCH_OF)


@pytest.mark.parametrize("short", [True, False])
@pytest.mark.parametrize("long", [True, False])
def test_adr_serie_di_un_timeframe_disattivabili_the_group_holds_only_the_series_the_choice_switches_on(
    short: bool, long: bool
) -> None:
    market, reads = FakeMarketDataAdapter(), FakeParallelReadsAdapter()
    settings = {"serie_breve": int(short), "serie_lungo": int(long)}

    ReadIndicatorsUseCase(market, reads, 15).execute(SourceRequest(None, "BTC", settings, NOW))

    [group] = reads.groups
    assert (SHORT in group, LONG in group) == (short, long)
    assert len(market.requests) == short + long


def test_adr_serie_di_un_timeframe_disattivabili_the_choice_lives_in_the_domain_of_the_sources() -> None:
    assert TimeframeSeriesChoice.__module__ == DOMAIN_MODULE
    assert (DOMAIN_OF_THE_SOURCES / "timeframe_series.py").is_file()
    assert TimeframeSeriesChoice.__name__ in READER.read_text(encoding="utf-8")


def test_adr_serie_di_un_timeframe_disattivabili_the_switches_are_of_the_adapter_for_the_indicators_on_by_default() -> (
    None
):
    assert set(TIMEFRAME_SERIES_PARAMETERS) <= set(INDICATORS_DECLARATION.parameters)
    assert not set(TIMEFRAME_SERIES_PARAMETERS) & {*INDICATORS.parameters, *PIVOTS.parameters, *DECLARATION.parameters}
    assert [(switch.default, switch.minimum, switch.maximum) for switch in TIMEFRAME_SERIES_PARAMETERS] == [
        (1, 0, 1)
    ] * 2
    assert TimeframeSeriesChoice.of({}) == TimeframeSeriesChoice(short=True, long=True)
