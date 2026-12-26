from datetime import UTC, datetime, timedelta

import pytest

from autotrading.domain.flows.cycle_schedule import CycleSchedule, delay_seconds, source_wait_of
from autotrading.domain.flows.cycle_start_time import CycleStartTime
from autotrading.domain.flows.errors import InvalidScheduleError

ANCHOR = datetime(2026, 11, 12, 10, 7, tzinfo=UTC)
QUARTER = timedelta(minutes=15)


def minutes_after_anchor(minutes: float) -> datetime:
    return ANCHOR + timedelta(minutes=minutes)


def test_an_anchor_without_time_zone_is_refused() -> None:
    with pytest.raises(InvalidScheduleError, match="pianificazione dei cicli non valida"):
        CycleSchedule(datetime(2026, 11, 12, 10, 7), QUARTER)


@pytest.mark.parametrize("interval", [timedelta(0), timedelta(minutes=-1)])
def test_an_interval_that_is_not_positive_is_refused(interval: timedelta) -> None:
    with pytest.raises(InvalidScheduleError):
        CycleSchedule(ANCHOR, interval)


def test_the_invalid_schedule_is_a_defect() -> None:
    assert InvalidScheduleError().status_code == 500


def test_no_cycle_is_due_before_the_anchor() -> None:
    assert CycleSchedule(ANCHOR, QUARTER).due_at(minutes_after_anchor(-1)) is None


@pytest.mark.parametrize(("minutes", "due"), [(0, 0), (14.99, 0), (15, 15), (16, 15), (31, 30)])
def test_the_due_cycle_is_the_latest_planned_instant_not_after_now(minutes: float, due: int) -> None:
    assert CycleSchedule(ANCHOR, QUARTER).due_at(minutes_after_anchor(minutes)) == minutes_after_anchor(due)


def test_before_the_anchor_the_next_cycle_is_the_anchor() -> None:
    assert CycleSchedule(ANCHOR, QUARTER).next_after(minutes_after_anchor(-5)) == ANCHOR


@pytest.mark.parametrize(("minutes", "following"), [(0, 15), (1, 15), (15, 30), (29, 30)])
def test_the_next_cycle_is_the_first_planned_instant_after_now(minutes: float, following: int) -> None:
    assert CycleSchedule(ANCHOR, QUARTER).next_after(minutes_after_anchor(minutes)) == minutes_after_anchor(following)


@pytest.mark.parametrize(
    ("interval", "wait"),
    [
        (timedelta(minutes=2), timedelta(seconds=30)),
        (timedelta(minutes=4), timedelta(seconds=60)),
        (timedelta(minutes=15), timedelta(seconds=60)),
    ],
)
def test_sources_wait_a_quarter_of_the_interval_and_never_beyond_a_minute(interval: timedelta, wait: timedelta) -> None:
    assert CycleSchedule(ANCHOR, interval).source_wait == wait


@pytest.mark.parametrize(("seconds", "delay"), [(0, None), (40, None), (60, None), (61, 61), (90, 90)])
def test_a_cycle_is_late_only_beyond_a_minute(seconds: int, delay: int | None) -> None:
    assert delay_seconds(ANCHOR, ANCHOR + timedelta(seconds=seconds)) == delay


def test_a_running_flow_with_its_anchor_has_its_cycles_planned() -> None:
    assert CycleSchedule.planned(True, ANCHOR, QUARTER) == CycleSchedule(ANCHOR, QUARTER)


def test_a_flow_not_running_or_without_anchor_has_no_cycle_planned() -> None:
    assert CycleSchedule.planned(False, ANCHOR, QUARTER) is None
    assert CycleSchedule.planned(True, None, QUARTER) is None


def test_the_wait_of_a_schedule_is_the_wait_of_its_interval() -> None:
    assert CycleSchedule(ANCHOR, timedelta(minutes=2)).source_wait == source_wait_of(timedelta(minutes=2))
    assert source_wait_of(timedelta(minutes=2)) == timedelta(seconds=30)


@pytest.mark.parametrize(
    ("interval", "limit"),
    [(QUARTER, timedelta(minutes=7, seconds=30)), (timedelta(minutes=1), timedelta(seconds=30))],
)
def test_the_attempts_of_a_cycle_end_within_half_the_interval_from_its_planned_instant(
    interval: timedelta, limit: timedelta
) -> None:
    planned_at = minutes_after_anchor(45)

    assert CycleSchedule(ANCHOR, interval).retry_limit(planned_at) == planned_at + limit


# R1.1.9, ADR orario-fisso-dei-cicli-sulla-griglia-dall-epoca: with a start time the cycles fall on its grid from the
# epoch, the first one not before the anchor.
MIDNIGHT = CycleStartTime(0, 0)
DAY = timedelta(days=1)
FOUR_HOURS = timedelta(hours=4)


def on_day(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=UTC)


def test_without_a_start_time_the_first_cycle_is_the_anchor() -> None:
    assert CycleSchedule(ANCHOR, QUARTER).first == ANCHOR
    assert CycleSchedule(ANCHOR, QUARTER, None) == CycleSchedule(ANCHOR, QUARTER)


@pytest.mark.parametrize(
    ("anchor", "interval", "start_time", "first"),
    [
        (on_day(15, 14, 30), DAY, MIDNIGHT, on_day(16, 0)),
        (on_day(15, 9, 10), FOUR_HOURS, MIDNIGHT, on_day(15, 12)),
        (on_day(15, 12), FOUR_HOURS, MIDNIGHT, on_day(15, 12)),
        (on_day(15, 9, 10), FOUR_HOURS, CycleStartTime(1, 30), on_day(15, 9, 30)),
        (on_day(15, 23, 59), DAY, CycleStartTime(23, 0), on_day(16, 23)),
        (on_day(15, 9, 10), QUARTER, MIDNIGHT, on_day(15, 9, 15)),
        # Two days count from the first of January 1970: the 15th of December 2026 is its day 20802, one of the grid.
        (on_day(15, 0), 2 * DAY, MIDNIGHT, on_day(15, 0)),
        (on_day(15, 9, 10), 2 * DAY, MIDNIGHT, on_day(17, 0)),
        (on_day(16, 9, 10), 2 * DAY, MIDNIGHT, on_day(17, 0)),
    ],
)
def test_with_a_start_time_the_first_cycle_is_the_first_instant_of_its_grid_not_before_the_anchor(
    anchor: datetime, interval: timedelta, start_time: CycleStartTime, first: datetime
) -> None:
    assert CycleSchedule(anchor, interval, start_time).first == first


def test_with_a_start_time_no_cycle_is_due_before_the_first_instant_of_the_grid() -> None:
    schedule = CycleSchedule(on_day(15, 14, 30), DAY, MIDNIGHT)

    assert schedule.due_at(on_day(15, 23, 59)) is None
    assert schedule.next_after(on_day(15, 14, 30)) == on_day(16, 0)


@pytest.mark.parametrize(
    ("now", "due", "following"),
    [
        (on_day(16, 0), on_day(16, 0), on_day(17, 0)),
        (on_day(16, 10), on_day(16, 0), on_day(17, 0)),
        # A cycle missed while the worker was down is run late, the latest one only, as without a start time.
        (on_day(19, 7), on_day(19, 0), on_day(20, 0)),
    ],
)
def test_with_a_start_time_the_cycles_follow_the_grid(now: datetime, due: datetime, following: datetime) -> None:
    schedule = CycleSchedule(on_day(15, 14, 30), DAY, MIDNIGHT)

    assert schedule.due_at(now) == due
    assert schedule.next_after(now) == following


def test_a_running_flow_with_a_start_time_plans_on_its_grid() -> None:
    planned = CycleSchedule.planned(True, on_day(15, 9, 10), FOUR_HOURS, MIDNIGHT)

    assert planned == CycleSchedule(on_day(15, 9, 10), FOUR_HOURS, MIDNIGHT)
    assert CycleSchedule.planned(False, on_day(15, 9, 10), FOUR_HOURS, MIDNIGHT) is None
