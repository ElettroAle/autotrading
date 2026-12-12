import threading
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime, timedelta

from autotrading.application.sources.ports import MarketDataPort
from autotrading.domain.sources.candle import Candle
from autotrading.domain.sources.market_snapshot import MarketSnapshot
from autotrading.domain.sources.source_adapter_declaration import SourceAdapterDeclaration
from autotrading.domain.sources.timeframe import Timeframe

type _Snapshots = Mapping[str, MarketSnapshot]
# The asset, the minutes of the interval, the number of candles and the start of the step of now.
type _CandlesKey = tuple[str, int, int, datetime]

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
# Every interval beyond the hour closes when an hour strikes, so within an hour no candle of theirs closes either.
_LONGEST_STEP = timedelta(hours=1)


class _MarketSnapshotsStore:
    """The current values of every asset of the market, one store for the whole process, lost when it stops.

    A reading is valid for the given seconds from the instant it arrived.
    """

    def __init__(self, validity_seconds: float, clock: Callable[[], float] = time.monotonic) -> None:
        self._validity_seconds = validity_seconds
        self._clock = clock
        self._guard = threading.Lock()
        self._reading: tuple[float, _Snapshots] | None = None

    def valid_or(self, read: Callable[[], _Snapshots]) -> _Snapshots:
        """The reading kept, while it is valid; otherwise the one read now, kept from the instant it arrived. An error
        of the read passes unchanged and nothing is kept.
        """
        # The guard is held while the exchange answers: the readings asked together wait for that one answer
        # instead of asking the exchange again, each for the same values.
        with self._guard:
            kept = self._valid()
            if kept is not None:
                return kept
            snapshots = read()
            self._reading = (self._clock(), snapshots)
            return snapshots

    def _valid(self) -> _Snapshots | None:
        if self._reading is None:
            return None
        arrived_at, snapshots = self._reading
        if self._clock() - arrived_at >= self._validity_seconds:
            return None
        return snapshots


def _step_of(minutes: int, now: datetime) -> datetime:
    """The start of the step of now within which no candle of the interval closes: a candle of the exchange closes on a
    multiple of its interval from the UTC epoch, a candle beyond the hour on the strike of an hour."""
    step = min(timedelta(minutes=minutes), _LONGEST_STEP)
    return now - (now - _EPOCH) % step


class _MarketCandlesStore:
    """The candles of the market read in the current step of each interval, one store for the whole process, lost when
    it stops (Bug 819, ADR candele-di-mercato-condivise-fra-i-cicli-concorrenti).

    The closed candles do not change while no new one closes, so the candles of a step answer every reading of that
    step; the candles of the past steps go when new ones are kept.
    """

    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._readings: dict[_CandlesKey, threading.Lock] = {}
        self._candles: dict[_CandlesKey, Sequence[Candle]] = {}

    def kept_or(
        self, asset: str, timeframe: Timeframe, count: int, now: datetime, read: Callable[[], Sequence[Candle]]
    ) -> Sequence[Candle]:
        """The candles kept for the step of now; otherwise the ones read now, kept for that step. An error of the read
        passes unchanged and nothing is kept, so the next reading asks again.
        """
        key = (asset, timeframe.minutes, count, _step_of(timeframe.minutes, now))
        # The lock of the key is held while the exchange answers: the readings of the same candles asked together wait
        # for that one answer, the readings of other candles do not wait.
        with self._reading_of(key):
            kept = self._kept(key)
            if kept is not None:
                return kept
            candles = read()
            self._keep(key, candles, now)
            return candles

    def kept(self) -> set[_CandlesKey]:
        with self._guard:
            return set(self._candles)

    def _reading_of(self, key: _CandlesKey) -> threading.Lock:
        with self._guard:
            return self._readings.setdefault(key, threading.Lock())

    def _kept(self, key: _CandlesKey) -> Sequence[Candle] | None:
        with self._guard:
            return self._candles.get(key)

    def _keep(self, key: _CandlesKey, candles: Sequence[Candle], now: datetime) -> None:
        with self._guard:
            self._candles = {kept: value for kept, value in self._candles.items() if _is_current(kept, now)}
            self._readings = {kept: lock for kept, lock in self._readings.items() if _is_current(kept, now)}
            self._candles[key] = candles


def _is_current(key: _CandlesKey, now: datetime) -> bool:
    _, minutes, _, step = key
    return step >= _step_of(minutes, now)


class ProcessMemoryMarketDataAdapter(MarketDataPort):
    """Decorates the market data of the exchange with a short memory in the process.

    The exchange answers the current values of every asset in one reading, so while that reading is valid every asset
    is answered from the store (R5.5.8, ADR valori-correnti-del-mercato-letti-una-volta-per-raccolta). The candles of
    an asset, an interval and a series are answered from the store until a new candle closes, so the cycles that read
    them together ask them once (Bug 819, ADR candele-di-mercato-condivise-fra-i-cicli-concorrenti). An error of the
    decorated port is never kept and passes unchanged; every other reading goes to the decorated port.

    The market data are public and the same for every tenant: the stores are not bound to one.
    """

    def __init__(
        self, decorated: MarketDataPort, store: _MarketSnapshotsStore, candles_store: _MarketCandlesStore
    ) -> None:
        self._decorated = decorated
        self._store = store
        self._candles_store = candles_store

    def declaration(self) -> SourceAdapterDeclaration:
        return self._decorated.declaration()

    def indicators_declaration(self) -> SourceAdapterDeclaration:
        return self._decorated.indicators_declaration()

    def timeframes(self) -> Sequence[Timeframe]:
        return self._decorated.timeframes()

    def candles(self, asset: str, timeframe: Timeframe, count: int, now: datetime) -> Sequence[Candle]:
        return self._candles_store.kept_or(
            asset, timeframe, count, now, lambda: self._decorated.candles(asset, timeframe, count, now)
        )

    def snapshots(self) -> Mapping[str, MarketSnapshot]:
        return self._store.valid_or(self._decorated.snapshots)

    def snapshot(self, asset: str) -> MarketSnapshot:
        snapshots = self.snapshots()
        if asset not in snapshots:
            # The decorated port says in its own words that it does not list the asset.
            return self._decorated.snapshot(asset)
        return snapshots[asset]
