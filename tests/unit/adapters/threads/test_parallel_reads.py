"""The reads of a group at once, awaited until every one has answered: what the market readings of an asset need (ADR
letture-di-mercato-di-un-asset-in-parallelo)."""

import threading

import pytest

from autotrading.adapters.outbound.threads.parallel_reads import ThreadPoolParallelReadsAdapter
from tests.fakes.cycles import FakeTransientError

MEETING_SECONDS = 5.0
# How long a read stays open to see whether the group is left before it ends.
STILL_READING_SECONDS = 0.05


def test_every_read_gives_its_answer_by_its_name() -> None:
    answers = ThreadPoolParallelReadsAdapter().read_all({"a": lambda: 1, "b": lambda: 2})

    assert answers == {"a": 1, "b": 2}


def test_no_read_gives_no_answer() -> None:
    assert ThreadPoolParallelReadsAdapter().read_all({}) == {}


def test_the_reads_run_together() -> None:
    every_read = threading.Barrier(3, timeout=MEETING_SECONDS)

    def meet() -> str:
        every_read.wait()
        return threading.current_thread().name

    answers = ThreadPoolParallelReadsAdapter().read_all({"a": meet, "b": meet, "c": meet})

    assert len(set(answers.values())) == 3
    assert threading.current_thread().name not in answers.values()


def test_every_read_has_answered_when_the_answers_come_back() -> None:
    started = threading.Event()
    finished: list[str] = []

    def slow() -> int:
        started.wait(MEETING_SECONDS)
        finished.append("slow")
        return 1

    def quick() -> int:
        started.set()
        return 2

    answers = ThreadPoolParallelReadsAdapter().read_all({"slow": slow, "quick": quick})

    assert answers == {"slow": 1, "quick": 2}
    assert finished == ["slow"]


def test_the_first_project_error_in_the_order_of_the_names_is_the_one_raised() -> None:
    first, second = FakeTransientError("prima lettura rifiutata"), FakeTransientError("seconda lettura rifiutata")
    second_failed = threading.Event()

    def fail_first() -> int:
        # The first in the order of the names fails last: the order of the names decides, not the order of the facts.
        second_failed.wait(MEETING_SECONDS)
        raise first

    def fail_second() -> int:
        second_failed.set()
        raise second

    with pytest.raises(FakeTransientError) as raised:
        ThreadPoolParallelReadsAdapter().read_all({"first": fail_first, "second": fail_second})

    assert raised.value is first


def test_an_error_is_raised_only_after_every_read_has_answered() -> None:
    error = FakeTransientError("lettura rifiutata")
    group_left, read_ended = threading.Event(), threading.Event()
    left_while_reading: list[bool] = []

    def fail() -> int:
        raise error

    def still_reading() -> int:
        left_while_reading.append(group_left.wait(STILL_READING_SECONDS))
        read_ended.set()
        return 1

    with pytest.raises(FakeTransientError):
        ThreadPoolParallelReadsAdapter().read_all({"failed": fail, "reading": still_reading})
    group_left.set()

    assert read_ended.wait(MEETING_SECONDS)
    assert left_while_reading == [False]


def test_a_defect_of_a_read_is_not_hidden() -> None:
    def broken() -> int:
        return 1 // 0

    with pytest.raises(ZeroDivisionError):
        ThreadPoolParallelReadsAdapter().read_all({"a": broken})


def test_no_thread_of_a_group_outlives_it() -> None:
    before = threading.active_count()

    ThreadPoolParallelReadsAdapter().read_all({"a": lambda: 1, "b": lambda: 2})

    assert threading.active_count() == before
