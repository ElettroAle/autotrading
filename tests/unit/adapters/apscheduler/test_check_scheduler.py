"""What the schedulers of the checks of the worker share on APScheduler (ADR controllo-giornaliero-delle-scadenze, ADR
sorveglianza-del-prezzo-per-lo-stop-che-segue)."""

import logging
import threading
from datetime import UTC, datetime, timedelta, timezone

import pytest

from autotrading.adapters.outbound.apscheduler.check_scheduler import (
    _FIRST_RUNS,
    _check_background_scheduler,
    _run_check,
)
from autotrading.adapters.outbound.apscheduler.periodic_check_scheduler import ApSchedulerPeriodicCheckSchedulerAdapter
from autotrading.domain.errors import AutotradingError

OPERATIONS = logging.getLogger("autotrading.tests.checks")
ROME_IN_WINTER = timezone(timedelta(hours=1))


class UnreachableExampleError(AutotradingError):
    def __init__(self) -> None:
        super().__init__("database non raggiungibile")


def _failing() -> None:
    raise UnreachableExampleError


def test_an_error_of_the_project_is_logged_with_the_logger_and_the_warning_given(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.WARNING, logger=OPERATIONS.name):
        _run_check("scadenze", _failing, OPERATIONS, "controllo di prova interrotto")

    [record] = caplog.records
    assert (record.name, record.getMessage()) == (OPERATIONS.name, "controllo di prova interrotto")
    assert record.__dict__["check"] == "scadenze"
    assert record.__dict__["error"] == "database non raggiungibile"


def test_a_check_that_succeeds_logs_nothing(caplog: pytest.LogCaptureFixture) -> None:
    runs: list[str] = []

    with caplog.at_level(logging.WARNING, logger=OPERATIONS.name):
        _run_check("scadenze", lambda: runs.append("scadenze"), OPERATIONS, "controllo di prova interrotto")

    assert runs == ["scadenze"]
    assert caplog.records == []


def test_the_scheduler_of_the_checks_waits_for_its_first_check_in_the_zone_given() -> None:
    scheduler = _check_background_scheduler(1, ROME_IN_WINTER)

    assert not scheduler.running
    assert scheduler.timezone == ROME_IN_WINTER


def test_the_first_run_of_a_check_is_due_at_once_and_left_out_of_the_next_instants() -> None:
    scheduler = _check_background_scheduler(1, UTC)
    scheduler.start(paused=True)
    checks = ApSchedulerPeriodicCheckSchedulerAdapter(scheduler)
    try:
        checks.keep_every("stop", timedelta(minutes=1), lambda: None)

        [first] = scheduler.get_jobs(jobstore=_FIRST_RUNS)
        assert first.next_run_time <= datetime.now(UTC)
        assert checks.next_instants()["stop"] - datetime.now(UTC) > timedelta(seconds=30)
    finally:
        checks.stop()


def test_the_first_run_of_a_check_never_runs_beside_its_periodic_run() -> None:
    scheduler = _check_background_scheduler(2, UTC)
    checks = ApSchedulerPeriodicCheckSchedulerAdapter(scheduler)
    running, most_running, runs = [0], [0], threading.Semaphore(0)
    guard = threading.Lock()

    def check() -> None:
        with guard:
            running[0] += 1
            most_running[0] = max(most_running[0], running[0])
        threading.Event().wait(0.3)
        with guard:
            running[0] -= 1
        runs.release()

    try:
        checks.keep_every("stop", timedelta(milliseconds=20), check)

        assert runs.acquire(timeout=5.0)
        assert runs.acquire(timeout=5.0)
        assert most_running[0] == 1
    finally:
        checks.stop()
