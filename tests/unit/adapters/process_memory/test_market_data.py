"""The current values of the market kept in the memory of the process for half a minute (R5.5.8, ADR
valori-correnti-del-mercato-letti-una-volta-per-raccolta), and the candles kept while no new one closes (Bug 819, ADR
candele-di-mercato-condivise-fra-i-cicli-concorrenti)."""

import threading
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from autotrading.adapters.outbound.process_memory.market_data import (
    ProcessMemoryMarketDataAdapter,
    _MarketCandlesStore,
    _MarketSnapshotsStore,
)
from autotrading.application.sources.errors import SourceUnavailableError
from autotrading.application.sources.ports import MarketDataPort
from autotrading.domain.sources.candle import Candle
from autotrading.domain.sources.market_snapshot import MarketSnapshot
from autotrading.domain.sources.timeframe import Timeframe
from tests.fakes.market_data import DEFAULT_SNAPSHOT, MARKET_DATA, FakeMarketDataAdapter

VALIDITY_SECONDS = 30.0
NOW = datetime(2026, 12, 10, 10, 7, tzinfo=UTC)
QUARTER, HOUR, FOUR_HOURS, DAY = Timeframe(15), Timeframe(60), Timeframe(240), Timeframe(1440)
CYCLES_MINUTE = datetime(2026, 12, 12, 11, 49, 56, tzinfo=UTC)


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


@pytest.fixture
def candles_store() -> _MarketCandlesStore:
    return _MarketCandlesStore()


def remembering(
    decorated: MarketDataPort, store: _MarketSnapshotsStore, candles_store: _MarketCandlesStore | None = None
) -> ProcessMemoryMarketDataAdapter:
    return ProcessMemoryMarketDataAdapter(decorated, store, candles_store or _MarketCandlesStore())


def at(hour: int, minute: int, second: int = 0) -> datetime:
    return CYCLES_MINUTE.replace(hour=hour, minute=minute, second=second)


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

    assert market.declaration() == exchange.declaration()
    assert market.indicators_declaration() == exchange.indicators_declaration()
    assert market.timeframes() == exchange.timeframes()
    assert exchange.requests == []


# The candles (Bug 819, ADR candele-di-mercato-condivise-fra-i-cicli-concorrenti)


def test_the_candles_are_the_ones_of_the_exchange(
    store: _MarketSnapshotsStore, candles_store: _MarketCandlesStore
) -> None:
    exchange = FakeMarketDataAdapter()

    candles = remembering(exchange, store, candles_store).candles("BTC", QUARTER, 3, CYCLES_MINUTE)

    assert candles == FakeMarketDataAdapter().candles("BTC", QUARTER, 3, CYCLES_MINUTE)
    assert exchange.requests == [("BTC", "15m", 3)]


def test_the_candles_asked_again_before_a_new_one_closes_answer_from_memory(
    store: _MarketSnapshotsStore, candles_store: _MarketCandlesStore
) -> None:
    exchange = FakeMarketDataAdapter()
    market = remembering(exchange, store, candles_store)

    first = market.candles("BTC", QUARTER, 3, at(11, 45))
    second = market.candles("BTC", QUARTER, 3, at(11, 59, 59))

    assert second == first
    assert exchange.requests == [("BTC", "15m", 3)]


def test_the_candles_are_read_again_once_a_new_one_closes(
    store: _MarketSnapshotsStore, candles_store: _MarketCandlesStore
) -> None:
    exchange = FakeMarketDataAdapter()
    market = remembering(exchange, store, candles_store)

    market.candles("BTC", QUARTER, 3, at(11, 49))
    candles = market.candles("BTC", QUARTER, 3, at(12, 0))

    assert exchange.requests == [("BTC", "15m", 3)] * 2
    assert candles[-1].closed_at == at(12, 0)


@pytest.mark.parametrize("timeframe", [HOUR, FOUR_HOURS, DAY])
def test_the_candles_of_an_hour_and_longer_are_kept_until_the_hour_strikes(
    store: _MarketSnapshotsStore, candles_store: _MarketCandlesStore, timeframe: Timeframe
) -> None:
    exchange = FakeMarketDataAdapter()
    market = remembering(exchange, store, candles_store)

    market.candles("BTC", timeframe, 3, at(11, 0))
    market.candles("BTC", timeframe, 3, at(11, 59, 59))
    kept_within_the_hour = len(exchange.requests)
    market.candles("BTC", timeframe, 3, at(12, 0))

    assert (kept_within_the_hour, len(exchange.requests)) == (1, 2)


def test_the_closing_of_a_candle_counts_from_the_utc_epoch(
    store: _MarketSnapshotsStore, candles_store: _MarketCandlesStore
) -> None:
    exchange = FakeMarketDataAdapter()
    market = remembering(exchange, store, candles_store)
    india = timezone(timedelta(hours=5, minutes=30))

    # 06:50 and 07:10 UTC: an hourly candle closed at 07:00 UTC between them, within the same hour of the local clock.
    market.candles("BTC", HOUR, 3, datetime(2026, 12, 12, 12, 20, tzinfo=india))
    market.candles("BTC", HOUR, 3, datetime(2026, 12, 12, 12, 40, tzinfo=india))

    assert len(exchange.requests) == 2


@pytest.mark.parametrize(("asset", "timeframe", "count"), [("ETH", QUARTER, 3), ("BTC", HOUR, 3), ("BTC", QUARTER, 30)])
def test_the_candles_of_another_asset_interval_or_series_are_asked_apart(
    store: _MarketSnapshotsStore, candles_store: _MarketCandlesStore, asset: str, timeframe: Timeframe, count: int
) -> None:
    exchange = FakeMarketDataAdapter()
    market = remembering(exchange, store, candles_store)
    market.candles("BTC", QUARTER, 3, CYCLES_MINUTE)

    market.candles(asset, timeframe, count, CYCLES_MINUTE)

    assert exchange.requests == [("BTC", "15m", 3), (asset, timeframe.label, count)]


def test_the_adapters_of_one_store_share_the_candles(
    store: _MarketSnapshotsStore, candles_store: _MarketCandlesStore
) -> None:
    exchange = FakeMarketDataAdapter()

    remembering(exchange, store, candles_store).candles("BTC", QUARTER, 3, at(11, 49))
    remembering(exchange, store, candles_store).candles("BTC", QUARTER, 3, at(11, 50))

    assert exchange.requests == [("BTC", "15m", 3)]


def test_an_error_of_the_candles_passes_unchanged_and_the_next_reading_asks_again(
    store: _MarketSnapshotsStore, candles_store: _MarketCandlesStore
) -> None:
    exchange = FakeMarketDataAdapter(refused={"15m"})
    market = remembering(exchange, store, candles_store)

    with pytest.raises(SourceUnavailableError) as raised:
        market.candles("BTC", QUARTER, 3, CYCLES_MINUTE)
    exchange.refused.clear()
    candles = market.candles("BTC", QUARTER, 3, CYCLES_MINUTE)

    assert str(raised.value) == f"fonte non raggiungibile: {MARKET_DATA}"
    assert candles == FakeMarketDataAdapter().candles("BTC", QUARTER, 3, CYCLES_MINUTE)
    assert exchange.requests == [("BTC", "15m", 3)] * 2


def test_the_candles_of_past_steps_go_when_new_ones_are_kept(candles_store: _MarketCandlesStore) -> None:
    exchange = FakeMarketDataAdapter()

    def read(timeframe: Timeframe, now: datetime) -> Sequence[Candle]:
        return candles_store.kept_or("BTC", timeframe, 3, now, lambda: exchange.candles("BTC", timeframe, 3, now))

    read(QUARTER, at(11, 49))
    read(FOUR_HOURS, at(11, 49))
    read(QUARTER, at(12, 1))

    assert candles_store.kept() == {("BTC", 15, 3, at(12, 0))}


class _HeldCandles(FakeMarketDataAdapter):
    """The exchange holds its answer on the candles of the assets the test names, until the test releases it."""

    def __init__(self, held: set[str]) -> None:
        super().__init__()
        self.held = held
        self.asked, self.answer = threading.Event(), threading.Event()

    def candles(self, asset: str, timeframe: Timeframe, count: int, now: datetime) -> Sequence[Candle]:
        if asset in self.held:
            self.asked.set()
            assert self.answer.wait(timeout=5)
        return super().candles(asset, timeframe, count, now)


def test_candles_asked_together_wait_for_one_reading_of_the_exchange(
    store: _MarketSnapshotsStore, candles_store: _MarketCandlesStore
) -> None:
    exchange = _HeldCandles({"BTC"})
    market = remembering(exchange, store, candles_store)
    answers: list[Sequence[Candle]] = []
    readers = [
        threading.Thread(target=lambda: answers.append(market.candles("BTC", QUARTER, 3, CYCLES_MINUTE)))
        for _ in range(4)
    ]

    for reader in readers:
        reader.start()
    assert exchange.asked.wait(timeout=5)
    exchange.answer.set()
    for reader in readers:
        reader.join(timeout=5)

    assert answers == [FakeMarketDataAdapter().candles("BTC", QUARTER, 3, CYCLES_MINUTE)] * 4
    assert exchange.requests == [("BTC", "15m", 3)]


def test_candles_of_another_series_do_not_wait_for_a_reading_in_progress(
    store: _MarketSnapshotsStore, candles_store: _MarketCandlesStore
) -> None:
    exchange = _HeldCandles({"BTC"})
    market = remembering(exchange, store, candles_store)
    held = threading.Thread(target=lambda: market.candles("BTC", QUARTER, 3, CYCLES_MINUTE))
    held.start()
    assert exchange.asked.wait(timeout=5)

    other = market.candles("ETH", QUARTER, 3, CYCLES_MINUTE)

    exchange.answer.set()
    held.join(timeout=5)
    assert other == FakeMarketDataAdapter().candles("ETH", QUARTER, 3, CYCLES_MINUTE)


def test_the_adapter_is_a_decorator_of_the_port_of_the_market_data() -> None:
    assert MarketDataPort in ProcessMemoryMarketDataAdapter.__bases__
