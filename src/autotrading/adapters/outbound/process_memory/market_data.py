import threading
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime

from autotrading.application.sources.ports import MarketDataPort
from autotrading.domain.sources.candle import Candle
from autotrading.domain.sources.market_snapshot import MarketSnapshot
from autotrading.domain.sources.source_adapter_declaration import SourceAdapterDeclaration
from autotrading.domain.sources.timeframe import Timeframe

type _Snapshots = Mapping[str, MarketSnapshot]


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


class ProcessMemoryMarketDataAdapter(MarketDataPort):
    """Decorates the market data of the exchange with a short memory of the current values in the process (R5.5.8, ADR
    valori-correnti-del-mercato-letti-una-volta-per-raccolta): the exchange answers the current values of every asset
    in one reading, so while that reading is valid every asset is answered from the store. An error of the decorated
    port is never kept and passes unchanged; every other reading goes to the decorated port.

    The current values are public and the same for every tenant: the store is not bound to one.
    """

    def __init__(self, decorated: MarketDataPort, store: _MarketSnapshotsStore) -> None:
        self._decorated = decorated
        self._store = store

    def declaration(self) -> SourceAdapterDeclaration:
        return self._decorated.declaration()

    def indicators_declaration(self) -> SourceAdapterDeclaration:
        return self._decorated.indicators_declaration()

    def timeframes(self) -> Sequence[Timeframe]:
        return self._decorated.timeframes()

    def candles(self, asset: str, timeframe: Timeframe, count: int, now: datetime) -> Sequence[Candle]:
        return self._decorated.candles(asset, timeframe, count, now)

    def snapshots(self) -> Mapping[str, MarketSnapshot]:
        return self._store.valid_or(self._decorated.snapshots)

    def snapshot(self, asset: str) -> MarketSnapshot:
        snapshots = self.snapshots()
        if asset not in snapshots:
            # The decorated port says in its own words that it does not list the asset.
            return self._decorated.snapshot(asset)
        return snapshots[asset]
