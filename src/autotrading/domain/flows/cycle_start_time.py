import re
from dataclasses import dataclass
from datetime import timedelta

from autotrading.domain.flows.errors import CycleStartTimeIntervalError, CycleStartTimeInvalidError

HOURS_IN_A_DAY = 24
MINUTES_IN_AN_HOUR = 60
DAY = timedelta(hours=HOURS_IN_A_DAY)
_HOURS_AND_MINUTES = re.compile(r"([0-9]{2}):([0-9]{2})")


@dataclass(frozen=True, slots=True)
class CycleStartTime:
    """The hours and minutes UTC the cycles of a flow start at, and every interval from there (R1.1.9).

    The instants count from the first of January 1970, so an interval of days keeps its days whatever the start of the
    flow (ADR orario-fisso-dei-cicli-sulla-griglia-dall-epoca).
    """

    hour: int
    minute: int

    def __post_init__(self) -> None:
        if not (0 <= self.hour < HOURS_IN_A_DAY and 0 <= self.minute < MINUTES_IN_AN_HOUR):
            raise CycleStartTimeInvalidError

    @classmethod
    def parsed(cls, text: str) -> CycleStartTime:
        """The start time written as HH:MM, as the user gives it and the configuration saves it."""
        match = _HOURS_AND_MINUTES.fullmatch(text.strip())
        if match is None:
            raise CycleStartTimeInvalidError
        return cls(int(match[1]), int(match[2]))

    @classmethod
    def optional(cls, text: str | None) -> CycleStartTime | None:
        """No text is no start time: the cycles start from the start of the flow (R1.2.1)."""
        return None if text is None else cls.parsed(text)

    @property
    def offset(self) -> timedelta:
        """How long after midnight UTC the cycles start."""
        return timedelta(hours=self.hour, minutes=self.minute)

    def check_interval(self, interval: timedelta) -> None:
        """Only an interval that divides a day, or a multiple of a day, falls at the same times every day."""
        if DAY % interval and interval % DAY:
            raise CycleStartTimeIntervalError

    def __str__(self) -> str:
        return f"{self.hour:02d}:{self.minute:02d}"


def text_of(start_time: CycleStartTime | None) -> str | None:
    """The start time as HH:MM, None without one: how the API, the MCP tools and the saved versions write it."""
    return None if start_time is None else str(start_time)
