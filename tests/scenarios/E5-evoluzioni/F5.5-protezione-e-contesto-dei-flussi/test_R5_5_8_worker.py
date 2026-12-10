"""The scenarios of R5.5.8 that the worker realizes: the reader of the indicators leaves out the series of a timeframe
the flow switched off (ADR serie-di-un-timeframe-disattivabili-nella-fonte-indicatori), and the current values of the
market are asked once for a collection, through the memory the worker mounts on the market data (ADR
valori-correnti-del-mercato-letti-una-volta-per-raccolta).
"""

from dataclasses import dataclass, field
from datetime import datetime

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from autotrading.adapters.outbound.process_memory.composition import process_memory_market_data_adapters
from autotrading.application.sources.ports import MarketDataPort, SourceRequest
from autotrading.application.sources.read_indicators import ReadIndicatorsUseCase
from tests.fakes.market_data import FakeMarketDataAdapter
from tests.fakes.parallel_reads import FakeParallelReadsAdapter

# The reading of the indicators of an asset, with the group of the readings it asks (Bug 796).
from tests.support.parallel_market_reads_steps import *  # noqa: F403
from tests.support.parallel_market_reads_steps import CYCLE_MINUTES, HOURLY, LONG, NOW, SHORT, IndicatorsReading

CURRENT_VALUES = ("prezzo", "mid_price", "open_interest", "funding_rate")
SERIES_OF_A_TIMEFRAME = ("timeframe", "MACD", "MACD.serie", "volume", "EMA20", "RSI14")
SHORT_PREFIX, LONG_PREFIX = "breve.", "lungo."
LAST_HOURLY_CLOSE = NOW.replace(minute=0)

scenarios(
    "E5-evoluzioni/F5.5-protezione-e-contesto-dei-flussi/R5.5.8-serie-di-un-timeframe-disattivabili/worker/R5.5.8-serie-di-un-timeframe-disattivabili.feature"
)


@dataclass
class _Clock:
    """Seconds of a monotonic clock the scenario moves by hand."""

    seconds: float = 1000.0

    def __call__(self) -> float:
        return self.seconds


@dataclass
class Collection:
    """The indicators of the assets of a flow read on the market data as the worker composes them: the exchange behind
    the memory of its current values."""

    exchange: FakeMarketDataAdapter = field(default_factory=FakeMarketDataAdapter)
    clock: _Clock = field(default_factory=_Clock)
    assets: tuple[str, ...] = ("BTC",)
    read: list[str] = field(default_factory=list)
    market: MarketDataPort = field(init=False)

    def __post_init__(self) -> None:
        self.market = process_memory_market_data_adapters(self.exchange, self.clock)

    def read_asset(self, asset: str, at: datetime = NOW) -> None:
        reader = ReadIndicatorsUseCase(self.market, FakeParallelReadsAdapter(), CYCLE_MINUTES)
        [value] = reader.execute(SourceRequest(None, asset, {}, at))
        assert value.values["prezzo"]
        self.read.append(asset)


@pytest.fixture
def collection() -> Collection:
    return Collection()


def has_the_series_of(prefix: str, values: dict[str, str]) -> bool:
    return all(f"{prefix}{name}" in values for name in SERIES_OF_A_TIMEFRAME)


# Given


@given("un flusso con la fonte indicatori attiva senza i parametri «serie_breve» e «serie_lungo»")
def flow_that_says_nothing_of_the_series(reading: IndicatorsReading) -> None:
    assert not {"serie_breve", "serie_lungo"} & set(reading.settings)


@given(parsers.parse("un flusso con la fonte indicatori attiva e «{key}» a {value:d}"))
def flow_with_one_switch(reading: IndicatorsReading, key: str, value: int) -> None:
    reading.settings[key] = value


@given(parsers.parse("un flusso con la fonte indicatori attiva, «{key}» a {value:d} e un indicatore esteso scelto"))
def flow_with_one_switch_and_an_extended_indicator(reading: IndicatorsReading, key: str, value: int) -> None:
    reading.settings.update({key: value, "fibonacci_candele": (100,)})


@given(
    parsers.parse(
        "un flusso con la fonte indicatori attiva, «serie_breve» a {short:d}, «serie_lungo» a {long:d} e "
        "«variazione_ore» {hours:d}"
    )
)
def flow_with_the_regime_data_only(reading: IndicatorsReading, short: int, long: int, hours: int) -> None:
    reading.settings.update(serie_breve=short, serie_lungo=long, variazione_ore=(hours,))


@given(
    parsers.parse(
        "un flusso con la fonte indicatori attiva, «serie_breve» a {short:d}, «serie_lungo» a {long:d}, senza trend su "
        "più giorni e senza dati di regime a ore"
    )
)
def flow_without_any_series(reading: IndicatorsReading, short: int, long: int) -> None:
    reading.settings.update(
        serie_breve=short, serie_lungo=long, tendenza_giorni=(), canale_giorni=(), estremi_ore=(), variazione_ore=()
    )


@given(
    parsers.parse("un flusso con la fonte indicatori attiva, «serie_chiusure» a {closes:d} e «serie_breve» a {short:d}")
)
def flow_with_the_closes_and_the_short_series_off(reading: IndicatorsReading, closes: int, short: int) -> None:
    reading.settings.update(serie_chiusure=closes, serie_breve=short)


@given(parsers.parse("un flusso con {count:d} asset e la fonte indicatori attiva"))
def flow_with_many_assets(collection: Collection, count: int) -> None:
    collection.assets = tuple(f"ASSET{index}" for index in range(count))


@given("che i valori correnti sono stati letti dall'exchange")
def current_values_already_read(collection: Collection) -> None:
    collection.read_asset("BTC")
    assert collection.exchange.snapshot_requests == 1


# When


@when("la fonte indicatori legge tutti gli asset del flusso")
def read_every_asset(collection: Collection) -> None:
    for asset in collection.assets:
        collection.read_asset(asset)


@when(parsers.parse("passano più di {seconds:d} secondi e la fonte indicatori legge un asset"))
def read_after_the_validity(collection: Collection, seconds: int) -> None:
    collection.clock.seconds += seconds + 0.001
    collection.read_asset("BTC")


# Then


@then("l'agente riceve i valori del timeframe breve e del timeframe lungo")
def both_timeframes_received(reading: IndicatorsReading) -> None:
    assert has_the_series_of(SHORT_PREFIX, reading.values)
    assert has_the_series_of(LONG_PREFIX, reading.values)
    assert reading.asked_inside_the_group() == [SHORT, LONG]


@then("le candele del timeframe breve non sono chieste all'exchange")
def short_candles_not_asked(reading: IndicatorsReading) -> None:
    assert reading.asked_inside_the_group() == [LONG]


@then("le candele del timeframe lungo non sono chieste all'exchange")
def long_candles_not_asked(reading: IndicatorsReading) -> None:
    assert reading.asked_inside_the_group() == [SHORT]


@then(parsers.parse("l'agente non riceve alcun valore che comincia con «{prefix}»"))
def no_value_of_the_timeframe(reading: IndicatorsReading, prefix: str) -> None:
    assert reading.values
    assert not [key for key in reading.values if key.startswith(prefix)]
    assert "dati_mancanti" not in reading.values


@then("l'agente riceve i valori del timeframe lungo e i valori correnti")
def long_and_current_values_received(reading: IndicatorsReading) -> None:
    assert has_the_series_of(LONG_PREFIX, reading.values)
    assert set(CURRENT_VALUES) <= set(reading.values)


@then("l'agente riceve i valori del timeframe breve e i valori correnti")
def short_and_current_values_received(reading: IndicatorsReading) -> None:
    assert has_the_series_of(SHORT_PREFIX, reading.values)
    assert set(CURRENT_VALUES) <= set(reading.values)


@then("all'exchange sono chieste solo le candele orarie e i valori correnti")
def only_hourly_candles_and_current_values_asked(reading: IndicatorsReading) -> None:
    assert reading.asked_inside_the_group() == [HOURLY]
    assert reading.reads.groups == [("hourly", "snapshot")]
    assert reading.market.snapshot_requests == 1


@then(parsers.parse("l'agente riceve prezzo, mid_price, open_interest, funding_rate e «{change}»"))
def current_values_and_the_change_received(reading: IndicatorsReading, change: str) -> None:
    assert set(reading.values) == {*CURRENT_VALUES, change}


@then("l'istante di riferimento del dato è la chiusura dell'ultima candela oraria")
def refers_to_the_last_hourly_close(reading: IndicatorsReading) -> None:
    assert reading.reference_at == LAST_HOURLY_CLOSE


@then("all'exchange sono chiesti solo i valori correnti")
def only_current_values_asked(reading: IndicatorsReading) -> None:
    assert reading.asked_inside_the_group() == []
    assert reading.reads.groups == [("snapshot",)]
    assert reading.market.snapshot_requests == 1
    assert set(reading.values) == set(CURRENT_VALUES)


@then("l'istante di riferimento del dato è l'istante della raccolta")
def refers_to_the_instant_of_the_collection(reading: IndicatorsReading) -> None:
    assert reading.reference_at == NOW


@then(parsers.parse("l'agente riceve «{received}» e non «{not_received}»"))
def closes_of_the_timeframe_on_only(reading: IndicatorsReading, received: str, not_received: str) -> None:
    assert received in reading.values
    assert not_received not in reading.values


@then("i valori correnti sono chiesti all'exchange una sola volta")
def current_values_asked_once(collection: Collection) -> None:
    assert len(collection.read) == len(collection.assets) > 1
    assert collection.exchange.snapshot_requests == 1


@then("i valori correnti sono chiesti di nuovo all'exchange")
def current_values_asked_again(collection: Collection) -> None:
    assert collection.exchange.snapshot_requests == 2
