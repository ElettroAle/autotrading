from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

from autotrading.domain.flows.errors import (
    UniverseMinimumAgeOutOfRangeError,
    UniverseSizeOutOfRangeError,
    UniverseVolumeDaysOutOfRangeError,
)

FEWEST_ASSETS = 1
MOST_ASSETS = 100
DEFAULT_ASSETS = 34
FEWEST_VOLUME_DAYS = 7
MOST_VOLUME_DAYS = 90
DEFAULT_VOLUME_DAYS = 30
LOWEST_MINIMUM_AGE_DAYS = 0
HIGHEST_MINIMUM_AGE_DAYS = 365
DEFAULT_MINIMUM_AGE_DAYS = 90
# The days of quotation the market data reach back: one more than the highest minimum age, so every age the user may
# ask for is told apart from a younger one, whatever the parameters (R7.2.4).
HISTORY_DAYS = HIGHEST_MINIMUM_AGE_DAYS + 1
# The universe changes in the first cycle from Monday at 00:00 UTC (R7.2.4).
UPDATE_WEEKDAY = 0
DAYS_IN_A_WEEK = 7


@dataclass(frozen=True, slots=True)
class DailyVolume:
    """One closed day of an asset: the closing price and the volume traded, in units of the asset."""

    day: date
    close: Decimal
    volume: Decimal

    @property
    def value(self) -> Decimal:
        """The volume of the day in the currency of the exchange: the closing price times the volume (R7.2.4)."""
        return self.close * self.volume


@dataclass(frozen=True, slots=True)
class AssetHistory:
    """An asset tradable on the account, its closed days and the first day it was quoted on, as far as the market data
    reach back."""

    asset: str
    days: tuple[DailyVolume, ...]
    listed_on: date

    def volume_over(self, first_day: date, today: date) -> Decimal:
        """The volume of the closed days from the first day to yesterday."""
        return sum((day.value for day in self.days if first_day <= day.day < today), Decimal(0))

    def age_days(self, today: date) -> int:
        return (today - self.listed_on).days


@dataclass(frozen=True, slots=True)
class UniverseEntry:
    """An asset of the universe: its place, its volume over the days of the universe and its age in days."""

    rank: int
    asset: str
    volume: Decimal
    age_days: int


@dataclass(frozen=True, slots=True)
class AssetUniverse:
    """The automatic choice of the assets of a flow: the first assets by volume of the last closed days, among those
    quoted for long enough (R7.2.4, ADR universo-automatico-degli-asset-per-volume).
    """

    size: int = DEFAULT_ASSETS
    volume_days: int = DEFAULT_VOLUME_DAYS
    minimum_age_days: int = DEFAULT_MINIMUM_AGE_DAYS

    def __post_init__(self) -> None:
        if not FEWEST_ASSETS <= self.size <= MOST_ASSETS:
            raise UniverseSizeOutOfRangeError
        if not FEWEST_VOLUME_DAYS <= self.volume_days <= MOST_VOLUME_DAYS:
            raise UniverseVolumeDaysOutOfRangeError
        if not LOWEST_MINIMUM_AGE_DAYS <= self.minimum_age_days <= HIGHEST_MINIMUM_AGE_DAYS:
            raise UniverseMinimumAgeOutOfRangeError

    @classmethod
    def of(cls, size: int | None, volume_days: int | None, minimum_age_days: int | None) -> AssetUniverse:
        """The universe with the parameters given, the default for each one missing."""
        return cls(
            DEFAULT_ASSETS if size is None else size,
            DEFAULT_VOLUME_DAYS if volume_days is None else volume_days,
            DEFAULT_MINIMUM_AGE_DAYS if minimum_age_days is None else minimum_age_days,
        )

    def chosen(
        self, histories: Iterable[AssetHistory], taken: frozenset[str], today: date
    ) -> tuple[UniverseEntry, ...]:
        """The first assets by volume of the last closed days, the oldest enough, alphabetical at equal volume; an asset
        another flow of the account has is left out and the next one takes its place (R1.1.2).
        """
        first_day = today - timedelta(days=self.volume_days)
        candidates = sorted(
            (
                (history.volume_over(first_day, today), history.asset, history.age_days(today))
                for history in histories
                if history.asset not in taken and history.age_days(today) >= self.minimum_age_days
            ),
            key=lambda candidate: (-candidate[0], candidate[1]),
        )
        return tuple(
            UniverseEntry(rank, asset, volume, age)
            for rank, (volume, asset, age) in enumerate(candidates[: self.size], start=1)
        )

    def __str__(self) -> str:
        return f"{self.size} asset per volume di {self.volume_days} giorni, quotati da almeno {self.minimum_age_days}"


@dataclass(frozen=True, slots=True)
class UniverseUpdate:
    """One update of the universe of a flow: when, the assets it chose and those that entered and left it."""

    updated_at: datetime
    assets: tuple[str, ...]
    entered: tuple[str, ...]
    exited: tuple[str, ...]

    @classmethod
    def following(cls, previous: tuple[str, ...], assets: tuple[str, ...], at: datetime) -> UniverseUpdate:
        """The update that replaces the previous assets of the flow with those chosen now."""
        entered = tuple(asset for asset in assets if asset not in previous)
        exited = tuple(asset for asset in previous if asset not in assets)
        return cls(at, assets, entered, exited)

    @property
    def next_update(self) -> datetime:
        return next_universe_update(self.updated_at)


@dataclass(frozen=True, slots=True)
class FlowUniverse:
    """The automatic universe of a flow as the user consults it: its parameters and its latest update, None before the
    first cycle (R7.2.4)."""

    parameters: AssetUniverse
    update: UniverseUpdate | None

    @property
    def next_update(self) -> datetime | None:
        """The first Monday at 00:00 UTC after the latest update; None before the first cycle, which chooses it."""
        return None if self.update is None else self.update.next_update


@dataclass(frozen=True, slots=True)
class UniverseRefresh:
    """What a cycle did with the universe of its flow: the update it saved, or, without one, why the previous universe
    stays (R7.2.4)."""

    update: UniverseUpdate | None
    failure: str = ""

    @classmethod
    def failed(cls, reason: str) -> UniverseRefresh:
        return cls(None, reason)

    @property
    def note(self) -> str:
        """What the record of the cycle says of the universe."""
        if self.update is None:
            return f"universo non aggiornato: {self.failure}"
        return f"universo aggiornato: {len(self.update.assets)} asset"


def next_universe_update(after: datetime) -> datetime:
    """The first Monday at 00:00 UTC strictly after the instant (R7.2.4)."""
    day = after.astimezone(UTC).date()
    days_ahead = (UPDATE_WEEKDAY - day.weekday()) % DAYS_IN_A_WEEK or DAYS_IN_A_WEEK
    return datetime.combine(day + timedelta(days=days_ahead), time(), UTC)


def utc_day(at: datetime) -> date:
    """The day of the instant in UTC: the days of the universe close at 00:00 UTC (R7.2.4)."""
    return at.astimezone(UTC).date()


def universe_due(last_update: datetime | None, now: datetime) -> bool:
    """The first cycle of the flow updates its universe, then the first cycle from each Monday at 00:00 UTC (R7.2.4)."""
    return last_update is None or now >= next_universe_update(last_update)
