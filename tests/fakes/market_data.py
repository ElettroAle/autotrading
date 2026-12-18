import threading
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from decimal import Decimal

from autotrading.application.sources.errors import SourceUnavailableError
from autotrading.domain.sources.candle import Candle
from autotrading.domain.sources.market_snapshot import MarketSnapshot
from autotrading.domain.sources.regime_data import REGIME_PARAMETERS
from autotrading.domain.sources.source_adapter_declaration import SourceAdapterDeclaration
from autotrading.domain.sources.timeframe import Timeframe

# A known shape that never repeats an indicator value, long enough for every series the flow may ask for.
DEFAULT_CLOSES = tuple(Decimal(100) + Decimal(index % 9) - 4 + Decimal(index) / 100 for index in range(400))
DEFAULT_SNAPSHOT = MarketSnapshot(Decimal(100), Decimal("100.5"), Decimal(1000), Decimal("0.0001"))
STANDARD_INTERVALS = tuple(Timeframe(minutes) for minutes in (1, 3, 5, 15, 30, 60, 120, 240, 480, 720, 1440))
MARKET_DECLARATION = SourceAdapterDeclaration("Hyperliquid", "dati di mercato", (), (), offers_history=True)
# As adapter of the indicators the market declares the parameters of the regime data too, as the real one (R5.5.4).
INDICATORS_DECLARATION = replace(MARKET_DECLARATION, parameters=REGIME_PARAMETERS)
# What the real adapter names when the exchange refuses a reading.
MARKET_DATA = "dati di mercato di Hyperliquid"
# Without a known range a candle spans one unit on each side of its close.
DEFAULT_SPREAD = Decimal(1)


@dataclass
class FakeMarketDataAdapter:
    """The market of the exchange as the test decides it: known closes, ranges (high, low) and volumes per timeframe,
    current values of the assets it lists."""

    closes: dict[tuple[str, str], Sequence[Decimal]] = field(default_factory=dict)
    ranges: dict[tuple[str, str], Sequence[tuple[Decimal, Decimal]]] = field(default_factory=dict)
    volumes: dict[tuple[str, str], Sequence[Decimal]] = field(default_factory=dict)
    # The current values of the assets the test names; every other asset asked has the default ones.
    current: dict[str, MarketSnapshot] = field(default_factory=dict)
    # How many times the current values of the whole market were asked.
    snapshot_requests: int = 0
    # The assets the exchange does not list.
    unlisted: set[str] = field(default_factory=set)
    requests: list[tuple[str, str, int]] = field(default_factory=list)
    published: Sequence[Timeframe] = STANDARD_INTERVALS
    declared: SourceAdapterDeclaration = MARKET_DECLARATION
    # The labels of the timeframes whose candles the exchange refuses.
    refused: set[str] = field(default_factory=set)
    # The most candle readings the exchange answers within one minute, as Hyperliquid limits the weight of the requests
    # of an address; the readings beyond it are refused. None: no limit.
    candles_per_minute: int | None = None
    _asked_per_minute: Counter[datetime] = field(default_factory=Counter, init=False, repr=False)
    _guard: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False, compare=False)

    def declaration(self) -> SourceAdapterDeclaration:
        return self.declared

    def indicators_declaration(self) -> SourceAdapterDeclaration:
        return replace(self.declared, parameters=INDICATORS_DECLARATION.parameters)

    def timeframes(self) -> Sequence[Timeframe]:
        return self.published

    def candles(self, asset: str, timeframe: Timeframe, count: int, now: datetime) -> Sequence[Candle]:
        self.requests.append((asset, timeframe.label, count))
        if timeframe.label in self.refused or self._beyond_the_limit(now):
            raise SourceUnavailableError(MARKET_DATA)
        key = (asset, timeframe.label)
        every_close = list(self.closes.get(key, DEFAULT_CLOSES))
        every_range = self.ranges.get(key, [(close + DEFAULT_SPREAD, close - DEFAULT_SPREAD) for close in every_close])
        closes, ranges = every_close[-count:], list(every_range)[-count:]
        # A known volume belongs to the last candles; the others have 5 plus their position among those read.
        known = list(self.volumes.get(key, ()))[-len(closes) :]
        volumes = [Decimal(5) + index for index in range(len(closes) - len(known))] + known
        span = timedelta(minutes=timeframe.minutes)
        last_close = now - (now - datetime.min.replace(tzinfo=now.tzinfo)) % span
        return [
            Candle(last_close - span * (len(closes) - 1 - index), close, volume, high, low)
            for index, (close, volume, (high, low)) in enumerate(zip(closes, volumes, ranges, strict=True))
        ]

    def _beyond_the_limit(self, now: datetime) -> bool:
        minute = now.replace(second=0, microsecond=0)
        with self._guard:
            self._asked_per_minute[minute] += 1
            asked = self._asked_per_minute[minute]
        return self.candles_per_minute is not None and asked > self.candles_per_minute

    def snapshots(self) -> Mapping[str, MarketSnapshot]:
        self.snapshot_requests += 1
        return _ListedSnapshots(self.current, frozenset(self.unlisted))

    def snapshot(self, asset: str) -> MarketSnapshot:
        try:
            return self.snapshots()[asset]
        except KeyError as error:
            raise SourceUnavailableError(MARKET_DATA) from error


class _ListedSnapshots(Mapping[str, MarketSnapshot]):
    """The current values of every asset the exchange lists: the default ones for an asset the test did not name."""

    def __init__(self, current: Mapping[str, MarketSnapshot], unlisted: frozenset[str]) -> None:
        self._current = dict(current)
        self._unlisted = unlisted

    def __getitem__(self, asset: str) -> MarketSnapshot:
        if asset in self._unlisted:
            # What a mapping owes who asks it a key it does not have.
            raise KeyError(asset)
        return self._current.get(asset, DEFAULT_SNAPSHOT)

    def __iter__(self) -> Iterator[str]:
        return iter(self._current)

    def __len__(self) -> int:
        return len(self._current)
