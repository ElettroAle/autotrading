"""APScheduler for real: the schedulers the worker composes run a cycle at the instants of its schedule and the checks
at once and then at their interval or day, and stop clean, with no run after the stop (ADR 0112, ADR
test-di-integrazione-degli-adapter-di-sistemi-esterni). Short intervals, synchronised on events.
"""

import threading
from datetime import UTC, datetime, time, timedelta

import pytest

from autotrading.adapters.outbound.apscheduler.composition import (
    apscheduler_adapters,
    apscheduler_daily_check_adapters,
    apscheduler_periodic_check_adapters,
)
from autotrading.application.flows.ports import CycleJob
from autotrading.domain.flows.cycle_schedule import CycleSchedule

pytestmark = pytest.mark.integration

WAITING_SECONDS = 5.0
SHORT = timedelta(milliseconds=200)
# Far enough that the daily instant never comes during the test: only the run at once does.
FAR_DAILY_INSTANT = time(3, 0, tzinfo=UTC)
# Long enough that a run after the stop would have happened, were the scheduler still running.
AFTER_THE_STOP_SECONDS = 4 * SHORT.total_seconds()


class Runs:
    """Counts the runs of a job and lets the test wait for a number of them."""

    def __init__(self) -> None:
        self.count = 0
        self._ran = threading.Condition()

    def __call__(self) -> None:
        with self._ran:
            self.count += 1
            self._ran.notify_all()

    def reached(self, count: int) -> bool:
        with self._ran:
            return self._ran.wait_for(lambda: self.count >= count, WAITING_SECONDS)

    def no_more_than(self, count: int) -> bool:
        with self._ran:
            return not self._ran.wait_for(lambda: self.count > count, AFTER_THE_STOP_SECONDS)


def test_a_cycle_runs_at_once_and_at_the_instants_of_its_schedule_until_the_scheduler_stops() -> None:
    scheduler = apscheduler_adapters()
    runs = Runs()

    scheduler.keep([CycleJob("flusso", CycleSchedule(datetime.now(UTC), SHORT), runs)])
    reached = runs.reached(3)
    scheduler.stop()
    stopped_at = runs.count

    assert reached
    assert runs.no_more_than(stopped_at)


def test_a_periodic_check_runs_at_once_and_at_every_interval_until_the_scheduler_stops() -> None:
    scheduler = apscheduler_periodic_check_adapters()
    runs = Runs()

    scheduler.keep_every("sorveglianza", SHORT, runs)
    reached = runs.reached(3)
    scheduler.stop()
    stopped_at = runs.count

    assert reached
    assert runs.no_more_than(stopped_at)


def test_a_daily_check_runs_at_once_and_waits_for_its_instant_of_the_next_day() -> None:
    scheduler = apscheduler_daily_check_adapters()
    runs = Runs()

    scheduler.keep_daily("scadenze", FAR_DAILY_INSTANT, runs)
    reached = runs.reached(1)
    next_instant = scheduler.next_instants()["scadenze"]
    scheduler.stop()

    assert reached
    assert (next_instant.hour, next_instant.minute) == (FAR_DAILY_INSTANT.hour, FAR_DAILY_INSTANT.minute)
    assert next_instant > datetime.now(UTC)
    assert runs.no_more_than(1)
