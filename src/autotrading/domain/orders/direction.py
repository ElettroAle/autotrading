from enum import StrEnum


class Direction(StrEnum):
    """The direction of a position: an order opens it or closes it."""

    LONG = "long"
    SHORT = "short"

    def buys(self, *, reduce_only: bool) -> bool:
        """Opening a long buys and closing it sells; the other way round for a short."""
        return (self is Direction.LONG) != reduce_only
