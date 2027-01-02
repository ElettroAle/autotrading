from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from autotrading.domain.flows.cycle_start_time import CycleStartTime
from autotrading.domain.flows.errors import InvalidScheduleError
from autotrading.domain.punctuality import PUNCTUALITY

# A source answers within a quarter of the interval, and never later than a minute (R1.2.5).
LONGEST_SOURCE_WAIT = timedelta(seconds=60)
SOURCE_WAIT_SHARE = 4
# The attempts of a cycle end well before the next one, and on data still fresh: within half the interval (ADR
# ritentativo-del-ciclo-entro-meta-dell-intervallo).
RETRY_WINDOW_SHARE = 2
# The origin of the grid of a start time: the days of an interval of days count from here (R1.1.9).
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class CycleSchedule:
    """The first cycle at the start or the resume of the flow, then one every interval from there (R1.2.1).

    With a start time the cycles fall on its grid from the epoch, the first one not before the start or the resume
    (R1.1.9, ADR orario-fisso-dei-cicli-sulla-griglia-dall-epoca).
    """

    anchor: datetime
    interval: timedelta
    start_time: CycleStartTime | None = None

    def __post_init__(self) -> None:
        if self.anchor.tzinfo is None or self.interval <= timedelta(0):
            raise InvalidScheduleError

    @classmethod
    def planned(
        cls,
        runs_cycles: bool,
        anchor: datetime | None,
        interval: timedelta,
        start_time: CycleStartTime | None = None,
    ) -> CycleSchedule | None:
        """Only a running flow stamped with its anchor has cycles planned (R1.7.3)."""
        if not runs_cycles or anchor is None:
            return None
        return cls(anchor, interval, start_time)

    @property
    def first(self) -> datetime:
        """The first planned instant: the anchor, or with a start time the first instant of its grid not before it."""
        if self.start_time is None:
            return self.anchor
        origin = EPOCH + self.start_time.offset
        return origin - (origin - self.anchor) // self.interval * self.interval

    def due_at(self, now: datetime) -> datetime | None:
        """The latest planned instant not after now; None before the first one."""
        first = self.first
        if now < first:
            return None
        return first + (now - first) // self.interval * self.interval

    def next_after(self, now: datetime) -> datetime:
        """The first planned instant strictly after now."""
        first = self.first
        if now < first:
            return first
        return first + ((now - first) // self.interval + 1) * self.interval

    def retry_limit(self, planned_at: datetime) -> datetime:
        """The last instant a new attempt of the cycle planned at that instant may start after its wait."""
        return planned_at + self.interval / RETRY_WINDOW_SHARE

    @property
    def source_wait(self) -> timedelta:
        return source_wait_of(self.interval)


def source_wait_of(interval: timedelta) -> timedelta:
    """How long the cycles of that interval wait for a source (R1.2.5)."""
    return min(interval / SOURCE_WAIT_SHARE, LONGEST_SOURCE_WAIT)


def delay_seconds(planned_at: datetime, started_at: datetime) -> int | None:
    """The delay of a late cycle in whole seconds; a cycle started within a minute of its instant is punctual."""
    delay = started_at - planned_at
    if delay <= PUNCTUALITY:
        return None
    return int(delay.total_seconds())
