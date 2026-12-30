"""The curve of a flow between its cycles, within 1000 points (R2.2.8, ADR
curva-dell-equity-dettagliata-con-i-cicli-marcati)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from autotrading.domain.flows.equity_curve import MAX_CURVE_POINTS, EquityPoint, curve_of

START = datetime(2026, 11, 12, 0, 0, tzinfo=UTC)


def cycle(minute: int) -> EquityPoint:
    return EquityPoint(START + timedelta(minutes=minute), Decimal(300), cycle=True)


def reading(minute: int) -> EquityPoint:
    return EquityPoint(START + timedelta(minutes=minute), Decimal(301), cycle=False)


def readings_of(curve: tuple[EquityPoint, ...]) -> list[EquityPoint]:
    return [point for point in curve if not point.cycle]


def test_the_cycles_and_the_readings_are_one_curve_from_the_oldest() -> None:
    curve = curve_of((cycle(0), cycle(10)), (reading(5), reading(15)))

    assert curve == (cycle(0), reading(5), cycle(10), reading(15))


def test_readings_that_fit_are_all_kept() -> None:
    readings = tuple(reading(minute) for minute in range(MAX_CURVE_POINTS - 1))

    curve = curve_of((cycle(-1),), readings)

    assert len(curve) == MAX_CURVE_POINTS
    assert readings_of(curve) == list(readings)


def test_one_reading_too_many_is_thinned_to_the_limit() -> None:
    readings = tuple(reading(minute) for minute in range(MAX_CURVE_POINTS))

    curve = curve_of((cycle(-1),), readings)

    assert len(curve) == MAX_CURVE_POINTS
    assert readings_of(curve)[-1] == readings[-1]


def test_the_readings_are_thinned_evenly_in_time_and_end_at_the_latest() -> None:
    cycles = tuple(cycle(-minute) for minute in range(MAX_CURVE_POINTS - 10, 0, -1))
    readings = tuple(reading(minute) for minute in range(100))

    kept = readings_of(curve_of(cycles, readings))

    assert kept == [reading(minute) for minute in range(9, 100, 10)]


def test_a_gap_without_readings_keeps_no_point_in_it() -> None:
    cycles = tuple(cycle(-minute) for minute in range(MAX_CURVE_POINTS - 4, 0, -1))
    readings = (*(reading(minute) for minute in range(5)), reading(1000))

    kept = readings_of(curve_of(cycles, readings))

    assert kept == [reading(4), reading(1000)]


def test_cycles_that_fill_the_curve_leave_no_room_for_readings() -> None:
    cycles = tuple(cycle(minute) for minute in range(MAX_CURVE_POINTS))

    assert curve_of(cycles, (reading(3),)) == cycles


def test_every_cycle_stays_even_beyond_the_limit() -> None:
    cycles = tuple(cycle(minute) for minute in range(MAX_CURVE_POINTS + 5))

    assert curve_of(cycles, (reading(3), reading(4))) == cycles


def test_a_curve_without_cycles_has_its_readings() -> None:
    assert curve_of((), (reading(1), reading(2))) == (reading(1), reading(2))
