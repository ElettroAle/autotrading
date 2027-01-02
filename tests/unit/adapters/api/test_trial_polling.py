"""The loop of the worker that runs the queued trials (ADR coda-delle-prove-nel-worker)."""

import logging
import threading

import pytest
from fastapi.testclient import TestClient

from autotrading.adapters.inbound.api.worker import TrialPolling, WorkerLoops, create_worker_api
from autotrading.application.flows.errors import TrialNotFoundError
from tests.support.worker import TOKEN, Worker


def test_the_interrupted_trials_are_queued_again_once_before_the_rounds(caplog: pytest.LogCaptureFixture) -> None:
    calls: list[str] = []
    stopping = threading.Event()

    def requeue() -> None:
        calls.append("requeue")
        if calls.count("requeue") == 1:
            raise TrialNotFoundError

    def process() -> None:
        calls.append("round")
        if calls.count("round") == 2:
            stopping.set()

    with caplog.at_level(logging.WARNING, logger="autotrading.trials"):
        TrialPolling(requeue, process, pause_seconds=0.0).run(stopping)

    assert calls == ["requeue", "requeue", "round", "round"]
    assert [record.getMessage() for record in caplog.records] == ["esecuzione delle prove interrotta"]


def test_the_trials_run_in_a_thread_of_their_own_while_the_worker_is_up() -> None:
    processed = threading.Event()
    loops = WorkerLoops(trials=TrialPolling(lambda: None, processed.set, pause_seconds=0.01))

    with TestClient(create_worker_api(TOKEN, Worker().for_tenant, loops)):
        assert processed.wait(5)
        [trials] = [thread for thread in threading.enumerate() if thread.name == "trials"]

    trials.join(5)
    assert not trials.is_alive()
