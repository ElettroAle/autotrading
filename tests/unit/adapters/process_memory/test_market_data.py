"""The current values of the market kept in the memory of the process for half a minute (R5.5.8, ADR
valori-correnti-del-mercato-letti-una-volta-per-raccolta)."""

import threading
from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from autotrading.adapters.outbound.process_memory.market_data import (
    ProcessMemoryMarketDataAdapter,
    _MarketSnapshotsStore,
)
from autotrading.application.sources.errors import SourceUnavailableError
from autotrading.application.sources.ports import MarketDataPort
from autotrading.domain.sources.market_snapshot import MarketSnapshot
from autotrading.domain.sources.timeframe import Timeframe
from tests.fakes.market_data import DEFAULT_SNAPSHOT, MARKET_DATA, FakeMarketDataAdapter

VALIDITY_SECONDS = 30.0
NOW = datetime(2026, 12, 10, 10, 7, tzinfo=UTC)


class _Clock:
    """Seconds of a monotonic clock the test moves by hand."""

    def __init__(self) -> None:
        self.seconds = 1000.0

    def __call__(self) -> float:
        return self.seconds


class _UnreachableOnce(FakeMarketDataAdapter):
    """The exchange refuses the current values the first time they are asked, then it answers."""

    def snapshots(self) -> Mapping[str, MarketSnapshot]:
        answer = super().snapshots()
        if self.snapshot_requests == 1:
            raise SourceUnavailableError(MARKET_DATA)
        return answer


@pytest.fixture
def clock() -> _Clock:
    return _Clock()


@pytest.fixture
def store(clock: _Clock) -> _MarketSnapshotsStore:
    return _MarketSnapshotsStore(VALIDITY_SECONDS, clock)


def remembering(decorated: MarketDataPort, store: _MarketSnapshotsStore) -> ProcessMemoryMarketDataAdapter:
    return ProcessMemoryMarketDataAdapter(decorated, store)


def test_the_current_values_of_every_asset_come_from_one_reading(store: _MarketSnapshotsStore) -> None:
    exchange = FakeMarketDataAdapter(current={"ETH": replace(DEFAULT_SNAPSHOT, price=Decimal(3000))})
    market = remembering(exchange, store)

    assert market.snapshot("BTC") == DEFAULT_SNAPSHOT
    assert market.snapshot("ETH").price == Decimal(3000)
    assert market.snapshots()["ETH"].price == Decimal(3000)
    assert exchange.snapshot_requests == 1


def test_a_reading_within_the_validity_answers_from_memory(store: _MarketSnapshotsStore, clock: _Clock) -> None:
    exchange = FakeMarketDataAdapter()
    market = remembering(exchange, store)
    market.snapshot("BTC")
    exchange.current["BTC"] = replace(DEFAULT_SNAPSHOT, price=Decimal(7))

    clock.seconds += VALIDITY_SECONDS - 0.001

    assert market.snapshot("BTC") == DEFAULT_SNAPSHOT
    assert exchange.snapshot_requests == 1


def test_a_reading_older_than_the_validity_is_read_again(store: _MarketSnapshotsStore, clock: _Clock) -> None:
    exchange = FakeMarketDataAdapter()
    market = remembering(exchange, store)
    market.snapshot("BTC")
    exchange.current["BTC"] = replace(DEFAULT_SNAPSHOT, price=Decimal(7))

    clock.seconds += VALIDITY_SECONDS

    assert market.snapshot("BTC").price == Decimal(7)
    assert exchange.snapshot_requests == 2


def test_the_validity_counts_from_the_instant_the_reading_arrived(store: _MarketSnapshotsStore, clock: _Clock) -> None:
    class _SlowExchange(FakeMarketDataAdapter):
        def snapshots(self) -> Mapping[str, MarketSnapshot]:
            clock.seconds += 3
            return super().snapshots()

    exchange = _SlowExchange()
    market = remembering(exchange, store)
    market.snapshot("BTC")

    clock.seconds += VALIDITY_SECONDS - 0.001
    market.snapshot("BTC")

    assert exchange.snapshot_requests == 1


def test_the_adapters_of_one_store_share_the_reading(store: _MarketSnapshotsStore) -> None:
    exchange = FakeMarketDataAdapter()

    remembering(exchange, store).snapshot("BTC")
    remembering(exchange, store).snapshot("ETH")

    assert exchange.snapshot_requests == 1


def test_an_error_of_the_exchange_passes_unchanged_and_is_not_kept(store: _MarketSnapshotsStore) -> None:
    exchange = _UnreachableOnce()
    market = remembering(exchange, store)

    with pytest.raises(SourceUnavailableError) as raised:
        market.snapshot("BTC")

    assert str(raised.value) == f"fonte non raggiungibile: {MARKET_DATA}"
    assert market.snapshot("BTC") == DEFAULT_SNAPSHOT
    assert exchange.snapshot_requests == 2


def test_an_asset_the_exchange_does_not_list_is_unavailable_as_the_exchange_says(
    store: _MarketSnapshotsStore,
) -> None:
    exchange = FakeMarketDataAdapter(unlisted={"GONE"})
    market = remembering(exchange, store)
    market.snapshot("BTC")

    with pytest.raises(SourceUnavailableError) as raised:
        market.snapshot("GONE")

    assert str(raised.value) == f"fonte non raggiungibile: {MARKET_DATA}"
    assert market.snapshot("BTC") == DEFAULT_SNAPSHOT


def test_readings_asked_together_wait_for_one_reading_of_the_exchange(store: _MarketSnapshotsStore) -> None:
    asked, answer = threading.Event(), threading.Event()

    class _HeldExchange(FakeMarketDataAdapter):
        def snapshots(self) -> Mapping[str, MarketSnapshot]:
            asked.set()
            assert answer.wait(timeout=5)
            return super().snapshots()

    exchange = _HeldExchange()
    market = remembering(exchange, store)
    answers: list[MarketSnapshot] = []
    readers = [threading.Thread(target=lambda: answers.append(market.snapshot("BTC"))) for _ in range(4)]

    for reader in readers:
        reader.start()
    assert asked.wait(timeout=5)
    answer.set()
    for reader in readers:
        reader.join(timeout=5)

    assert answers == [DEFAULT_SNAPSHOT] * 4
    assert exchange.snapshot_requests == 1


def test_every_other_reading_goes_to_the_exchange(store: _MarketSnapshotsStore) -> None:
    exchange = FakeMarketDataAdapter()
    market = remembering(exchange, store)

    first = market.candles("BTC", Timeframe(15), 3, NOW)
    second = market.candles("BTC", Timeframe(15), 3, NOW)

    assert first == second == exchange.candles("BTC", Timeframe(15), 3, NOW)
    assert exchange.requests == [("BTC", "15m", 3)] * 3
    assert market.declaration() == exchange.declaration()
    assert market.indicators_declaration() == exchange.indicators_declaration()
    assert market.timeframes() == exchange.timeframes()


def test_the_adapter_is_a_decorator_of_the_port_of_the_market_data() -> None:
    assert MarketDataPort in ProcessMemoryMarketDataAdapter.__bases__
