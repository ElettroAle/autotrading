from enum import StrEnum


class Direction(StrEnum):
    """The direction of a position: an order opens it or closes it."""

    LONG = "long"
    SHORT = "short"

    def buys(self, *, reduce_only: bool) -> bool:
        """Opening a long buys and closing it sells; the other way round for a short."""
        return (self is Direction.LONG) != reduce_only

    @property
    def opposite(self) -> Direction:
        """The side a reversal turns the position to (R1.4.10)."""
        return Direction.SHORT if self is Direction.LONG else Direction.LONG
