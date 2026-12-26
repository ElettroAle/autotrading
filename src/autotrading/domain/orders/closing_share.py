from dataclasses import dataclass
from decimal import Decimal

from autotrading.domain.orders.errors import ClosingPercentOutOfRangeError

LOWEST_PERCENT, WHOLE_PERCENT = 1, 100


@dataclass(frozen=True, slots=True)
class ClosingShare:
    """The part of a position a close takes, as a percentage of it from 1 to 100: 100 is the whole position (R5.4.1)."""

    percent: int = WHOLE_PERCENT

    def __post_init__(self) -> None:
        if not LOWEST_PERCENT <= self.percent <= WHOLE_PERCENT:
            raise ClosingPercentOutOfRangeError(self.percent)

    @classmethod
    def of(cls, percent: int | None) -> ClosingShare:
        """The share a user asks for: none is the whole position."""
        return cls(WHOLE_PERCENT if percent is None else percent)

    @property
    def fraction(self) -> Decimal:
        return Decimal(self.percent) / WHOLE_PERCENT

    @property
    def is_whole(self) -> bool:
        return self.percent == WHOLE_PERCENT


WHOLE_POSITION = ClosingShare()
