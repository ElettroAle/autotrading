"""The steps of the scenarios on the candles of the market shared between the cycles that read them together (R1.3.3,
Bug 819, ADR candele-di-mercato-condivise-fra-i-cicli-concorrenti).

The cycles run as the worker composes them, on the market data behind the memory of the process; the exchange answers
a limited number of candle readings within a minute, as Hyperliquid limits the weight of the requests of an address.
"""

from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import datetime

import pytest
from pytest_bdd import given, parsers, then, when

from autotrading.domain.flows.cycle_interval import CycleInterval
from autotrading.domain.flows.flow_configuration import FlowConfiguration
from tests.support.flow_cycles import FlowCycles, at

USER = "studio"
INDICATORS = "indicatori"
SEVEN_FLOWS = tuple(f"Studio {number}" for number in range(1, 8))
COMMON_ASSETS = tuple(f"ASSET{number:02d}" for number in range(1, 35))
# The flows with few assets read three of the common ones, as «Studio 11» read BTC beside the larger flows.
FEW_ASSETS = COMMON_ASSETS[:3]
CYCLES_MINUTE = "11:45"
# Enough for every series of the common assets once (34 assets on two timeframes), not for seven cycles each asking
# its own.
CANDLES_PER_MINUTE = 100
HOURLY_FLOWS = ("orario-1", "orario-2")
HOURLY, LONG = "1h", "4h"
REFUSING_FLOW = "alfa"


@dataclass
class SharedCandles:
    """The flows of the scenario and what each of their cycles received."""

    flow_cycles: FlowCycles
    assets_of: dict[str, tuple[str, ...]] = field(default_factory=dict)
    received: dict[str, set[str]] = field(default_factory=dict)
    absent: dict[str, list[tuple[str, str]]] = field(default_factory=dict)
    asked_before: int = 0

    def add_flow(self, name: str, assets: tuple[str, ...], started: str, interval: int = 15) -> None:
        def every(configuration: FlowConfiguration) -> FlowConfiguration:
            return replace(configuration, cycle_interval=CycleInterval(interval))

        self.flow_cycles.add_flow(USER, name, assets=assets, sources=(INDICATORS,), started=started)
        self.flow_cycles.reconfigure(name, every)
        self.assets_of[name] = assets

    def run(self, name: str, clock: str) -> None:
        """Runs the cycle of the flow and keeps the assets of the indicators it received and the sources it missed."""
        cycles = self.flow_cycles
        cycles.run(name, clock)
        record = cycles.last_record(name)
        self.absent[name] = [(absent.source, absent.reason) for absent in record.absent_sources]
        entries = cycles.context()["fonti"]
        assert isinstance(entries, list)
        self.received[name] = {entry["asset"] for entry in entries if entry["fonte"] == INDICATORS}

    def asked(self, asset: str, label: str) -> int:
        return [(asked, timeframe) for asked, timeframe, _ in self.flow_cycles.market.requests].count((asset, label))

    def last_reference_of(self, asset: str) -> datetime:
        """The instant the last indicators of the asset refer to: the close of the last short candle."""
        tenant_id = self.flow_cycles.platform.tenant_of(USER)
        samples = self.flow_cycles.samples_of(tenant_id).samples
        return [sample for sample in samples if (sample.source, sample.asset) == (INDICATORS, asset)][-1].reference_at


@pytest.fixture
def shared(flow_cycles: FlowCycles) -> SharedCandles:
    flow_cycles.remember_the_market()
    return SharedCandles(flow_cycles)


# Given


@given("sette flussi con la fonte indicatori i cui cicli partono nello stesso minuto")
def seven_flows_in_the_same_minute(shared: SharedCandles) -> None:
    shared.flow_cycles.market.candles_per_minute = CANDLES_PER_MINUTE
    for name in SEVEN_FLOWS:
        shared.add_flow(name, FEW_ASSETS, started="11:00")


@given("34 asset in comune fra cinque di loro")
def common_assets_of_five(shared: SharedCandles) -> None:
    for name in SEVEN_FLOWS[:5]:
        shared.flow_cycles.reconfigure(name, lambda configuration: replace(configuration, assets=COMMON_ASSETS))
        shared.assets_of[name] = COMMON_ASSETS
    assert len(COMMON_ASSETS) == 34


@given(parsers.parse("un ciclo che ha letto le candele orarie di BTC alle {clock}"))
def cycle_read_the_hourly_candles(shared: SharedCandles, clock: str) -> None:
    first, second = HOURLY_FLOWS
    shared.add_flow(first, ("BTC",), started="10:49", interval=60)
    shared.add_flow(second, ("BTC",), started="11:03", interval=60)
    shared.run(first, clock)
    shared.asked_before = shared.asked("BTC", HOURLY)
    assert shared.asked_before == 1


@given("Hyperliquid che rifiuta la lettura delle candele")
def exchange_refuses_the_candles(shared: SharedCandles) -> None:
    shared.flow_cycles.market.refused.update({"15m", LONG})
    shared.assets_of[REFUSING_FLOW] = ("BTC",)


# When


@when("i cicli raccolgono i dati delle fonti")
def cycles_collect(shared: SharedCandles) -> None:
    for name in SEVEN_FLOWS:
        shared.run(name, CYCLES_MINUTE)


@when(parsers.parse("un altro ciclo le chiede alle {clock}"))
def another_cycle_asks(shared: SharedCandles, clock: str) -> None:
    shared.run(HOURLY_FLOWS[1], clock)


@when("il ciclo raccoglie i dati delle fonti")
def the_cycle_collects(shared: SharedCandles) -> None:
    shared.run(REFUSING_FLOW, "10:00")


# Then


@then("ogni ciclo riceve la fonte indicatori per tutti i suoi asset")
def every_cycle_receives_the_indicators(shared: SharedCandles) -> None:
    assert {name: shared.absent[name] for name in SEVEN_FLOWS} == {name: [] for name in SEVEN_FLOWS}
    assert {name: shared.received[name] for name in SEVEN_FLOWS} == {
        name: set(shared.assets_of[name]) for name in SEVEN_FLOWS
    }


@then("le candele di un asset, di un intervallo e di una serie si chiedono a Hyperliquid una volta sola")
def every_series_asked_once(shared: SharedCandles) -> None:
    asked = Counter(shared.flow_cycles.market.requests)
    assert {asset for asset, _, _ in asked} == set(COMMON_ASSETS)
    assert set(asked.values()) == {1}


@then("le candele si chiedono di nuovo a Hyperliquid")
def candles_asked_again(shared: SharedCandles) -> None:
    assert shared.asked("BTC", HOURLY) == shared.asked_before + 1


@then(parsers.parse("comprendono la candela chiusa alle {clock}"))
def include_the_new_candle(shared: SharedCandles, clock: str) -> None:
    assert shared.last_reference_of("BTC") == at(clock)


@then(parsers.parse("la fonte indicatori risulta assente con il motivo «{reason}»"))
def indicators_absent(shared: SharedCandles, reason: str) -> None:
    assert shared.absent[REFUSING_FLOW] == [(INDICATORS, reason)]
    assert shared.received[REFUSING_FLOW] == set()


@then("il ciclo successivo chiede di nuovo le candele a Hyperliquid")
def next_cycle_asks_again(shared: SharedCandles) -> None:
    asked_before = shared.asked("BTC", LONG)
    shared.run(REFUSING_FLOW, "10:15")
    assert asked_before >= 1
    assert shared.asked("BTC", LONG) == asked_before + 1
