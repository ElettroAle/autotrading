"""The steps of the scenarios on the market readings of an asset asked together by the indicators source (R1.3.3,
Bug 796, ADR letture-di-mercato-di-un-asset-in-parallelo).

The reader of the indicators runs on the market of the test; the group of readings is the one the reader hands to the
port of the parallel reads.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime

import pytest
from pytest_bdd import given, parsers, then, when

from autotrading.adapters.outbound.threads.parallel_reads import ThreadPoolParallelReadsAdapter
from autotrading.application.sources.errors import SourceUnavailableError
from autotrading.application.sources.ports import ParallelReadsPort, SourceRequest
from autotrading.application.sources.read_indicators import ReadIndicatorsUseCase
from autotrading.domain.errors import AutotradingError
from autotrading.domain.sources.source_parameter import SourceParameterValue
from autotrading.domain.sources.source_sample import SourceValue
from tests.fakes.market_data import DEFAULT_CLOSES, FakeMarketDataAdapter
from tests.fakes.parallel_reads import FakeParallelReadsAdapter

ASSET = "BTC"
CYCLE_MINUTES = 15
NOW = datetime(2026, 12, 10, 10, 7, tzinfo=UTC)
SHORT, LONG, DAILY, HOURLY = "15m", "4h", "1d", "1h"
# The readings of a group, by the names the reader gives them, in the order it asks them.
CHOSEN_BY_EVERY_FLOW = ("short", "long", "snapshot")
EVERY_READING = ("short", "long", "daily", "hourly", "snapshot")
CHANGE_OVER_336_HOURS = "tendenza.variazione_336h"


@dataclass
class IndicatorsReading:
    """One reading of the indicators of an asset: the market, what the flow chose and what the reader gave."""

    market: FakeMarketDataAdapter = field(default_factory=FakeMarketDataAdapter)
    reads: FakeParallelReadsAdapter = field(default_factory=FakeParallelReadsAdapter)
    settings: dict[str, SourceParameterValue] = field(default_factory=dict)
    values: dict[str, str] = field(default_factory=dict)
    reference_at: datetime | None = None
    error: AutotradingError | None = None

    def value_with(self, reads: ParallelReadsPort) -> SourceValue:
        request = SourceRequest(None, ASSET, self.settings, NOW)
        [value] = ReadIndicatorsUseCase(self.market, reads, CYCLE_MINUTES).execute(request)
        return value

    def read_with(self, reads: ParallelReadsPort) -> dict[str, str]:
        return dict(self.value_with(reads).values)

    def asked_inside_the_group(self) -> list[str]:
        return [label for _, label, _ in self.market.requests]


@pytest.fixture
def reading() -> IndicatorsReading:
    return IndicatorsReading()


# Given


@given("un flusso con la fonte indicatori attiva, il trend su più giorni e i dati di regime a ore scelti")
def flow_with_every_reading(reading: IndicatorsReading) -> None:
    reading.settings.update(tendenza_giorni=(7,), estremi_ore=(24,), variazione_ore=(48,))


@given("un flusso con la fonte indicatori attiva, senza trend su più giorni e senza dati di regime a ore")
def flow_without_chosen_readings(reading: IndicatorsReading) -> None:
    reading.settings.update(tendenza_giorni=(), canale_giorni=(), estremi_ore=(), variazione_ore=())


@given("un flusso con la fonte indicatori attiva")
def flow_with_indicators(reading: IndicatorsReading) -> None:
    assert not reading.settings


@given(parsers.parse("un flusso con la fonte indicatori attiva e i dati di regime a {hours:d} ore"))
def flow_with_regime_hours(reading: IndicatorsReading, hours: int) -> None:
    reading.settings.update(variazione_ore=(hours,))


@given("l'exchange rifiuta la lettura delle candele del timeframe lungo")
def long_candles_refused(reading: IndicatorsReading) -> None:
    reading.market.refused.add(LONG)


@given(parsers.parse("l'exchange ha solo {count:d} candele orarie dell'asset"))
def few_hourly_candles(reading: IndicatorsReading, count: int) -> None:
    reading.market.closes[ASSET, HOURLY] = DEFAULT_CLOSES[:count]


# When


@when("la fonte indicatori legge un asset")
def read_the_asset(reading: IndicatorsReading) -> None:
    try:
        value = reading.value_with(reading.reads)
    except SourceUnavailableError as error:
        reading.error = error
        return
    reading.values, reading.reference_at = dict(value.values), value.reference_at


# Then


@then(
    "le candele del timeframe breve, del timeframe lungo, giornaliere e orarie e i valori correnti dell'asset sono "
    "chiesti in un solo gruppo di letture parallele"
)
def one_group_with_every_reading(reading: IndicatorsReading) -> None:
    assert reading.reads.groups == [EVERY_READING]
    assert reading.asked_inside_the_group() == [SHORT, LONG, DAILY, HOURLY]


@then("i valori che l'agente riceve sono gli stessi che riceveva con le letture in sequenza")
def same_values_as_in_sequence(reading: IndicatorsReading) -> None:
    in_sequence = reading.values
    assert in_sequence
    assert reading.read_with(ThreadPoolParallelReadsAdapter()) == in_sequence


@then(
    "il gruppo di letture parallele contiene solo le candele del timeframe breve, quelle del timeframe lungo e i "
    "valori correnti"
)
def group_with_the_chosen_readings_only(reading: IndicatorsReading) -> None:
    assert reading.reads.groups == [CHOSEN_BY_EVERY_FLOW]
    assert reading.asked_inside_the_group() == [SHORT, LONG]


@then(parsers.parse("la lettura fallisce con «{reason}»"))
def reading_fails(reading: IndicatorsReading, reason: str) -> None:
    assert reading.reads.groups == [CHOSEN_BY_EVERY_FLOW]
    assert str(reading.error) == reason


@then(parsers.parse("la variazione a {hours:d} ore è dichiarata tra i dati mancanti"))
def change_declared_missing(reading: IndicatorsReading, hours: int) -> None:
    assert hours == 336
    assert CHANGE_OVER_336_HOURS not in reading.values
    assert reading.values["dati_mancanti"] == f"{CHANGE_OVER_336_HOURS}: storico di 100 candele orarie"


@then("gli altri valori arrivano")
def other_values_arrive(reading: IndicatorsReading) -> None:
    expected = {"prezzo", "mid_price", "open_interest", "funding_rate", "breve.EMA20", "lungo.EMA20"}
    assert expected <= set(reading.values)
