from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from operator import attrgetter

# What a chart is drawn with at most, so the page stays quick (R2.2.8).
MAX_CURVE_POINTS = 1000


@dataclass(frozen=True, slots=True)
class EquityPoint:
    """A point of the equity curve of a flow, and whether a cycle recorded it (R2.2.8)."""

    instant: datetime
    equity: Decimal
    cycle: bool


def curve_of(cycles: Sequence[EquityPoint], readings: Sequence[EquityPoint]) -> tuple[EquityPoint, ...]:
    """The points of the cycles and of the readings between them, both given from the oldest, as one curve.

    Every cycle stays; the readings share the room the cycles leave up to the limit of the points, none when the cycles
    fill it (ADR curva-dell-equity-dettagliata-con-i-cicli-marcati).
    """
    kept = _thinned(readings, MAX_CURVE_POINTS - len(cycles))
    return tuple(sorted((*cycles, *kept), key=attrgetter("instant")))


def _thinned(readings: Sequence[EquityPoint], room: int) -> Sequence[EquityPoint]:
    """At most as many readings as the room, spread evenly in time: the latest of each equal slice of their span."""
    if room <= 0:
        return ()
    if len(readings) <= room:
        return readings
    first = readings[0].instant
    span = readings[-1].instant - first
    by_slice = {min((reading.instant - first) * room // span, room - 1): reading for reading in readings}
    return tuple(by_slice.values())
