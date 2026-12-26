from datetime import timedelta

import pytest

from autotrading.domain.flows.cycle_start_time import CycleStartTime, text_of
from autotrading.domain.flows.errors import CycleStartTimeIntervalError, CycleStartTimeInvalidError
from autotrading.domain.flows.flow_setting import FlowSetting

INVALID = "orario di partenza nella forma HH:MM, da 00:00 a 23:59"
INCOMPATIBLE = "con un orario di partenza l'intervallo divide 24 ore o ne è un multiplo"


@pytest.mark.parametrize(("text", "hour", "minute"), [("00:00", 0, 0), ("09:30", 9, 30), (" 23:59 ", 23, 59)])
def test_reads_hours_and_minutes_utc(text: str, hour: int, minute: int) -> None:
    assert CycleStartTime.parsed(text) == CycleStartTime(hour, minute)


# Digits of other scripts too: the start time is written with the digits of the API and of the dashboard.
FULL_WIDTH = "\uff11\uff12:\uff13\uff10"


@pytest.mark.parametrize("text", ["", "0:00", "24:00", "12:60", "12-30", "12:30:00", "ab:cd", FULL_WIDTH])
def test_refuses_a_text_that_is_not_a_time_of_the_day(text: str) -> None:
    with pytest.raises(CycleStartTimeInvalidError, match=INVALID) as refusal:
        CycleStartTime.parsed(text)

    assert refusal.value.setting is FlowSetting.CYCLE_START_TIME
    assert refusal.value.details == {"field": "cycle_start_time"}


@pytest.mark.parametrize(("hour", "minute"), [(-1, 0), (24, 0), (0, -1), (0, 60)])
def test_refuses_hours_or_minutes_out_of_the_day(hour: int, minute: int) -> None:
    with pytest.raises(CycleStartTimeInvalidError):
        CycleStartTime(hour, minute)


def test_nothing_given_is_no_start_time() -> None:
    assert CycleStartTime.optional(None) is None
    assert CycleStartTime.optional("04:15") == CycleStartTime(4, 15)


def test_the_offset_is_the_time_from_midnight_utc() -> None:
    assert CycleStartTime(4, 15).offset == timedelta(hours=4, minutes=15)


def test_the_text_is_hours_and_minutes_with_two_digits_and_none_without_a_start_time() -> None:
    assert str(CycleStartTime(4, 5)) == "04:05"
    assert text_of(CycleStartTime(4, 5)) == "04:05"
    assert text_of(None) is None


@pytest.mark.parametrize("minutes", [1, 5, 15, 45, 60, 90, 240, 480, 720, 1440, 2880])
def test_takes_an_interval_that_divides_a_day_or_is_a_multiple_of_it(minutes: int) -> None:
    CycleStartTime(0, 0).check_interval(timedelta(minutes=minutes))


@pytest.mark.parametrize("minutes", [7, 50, 100, 1000, 1441, 2000])
def test_refuses_an_interval_that_neither_divides_a_day_nor_is_a_multiple_of_it(minutes: int) -> None:
    with pytest.raises(CycleStartTimeIntervalError, match=INCOMPATIBLE) as refusal:
        CycleStartTime(0, 0).check_interval(timedelta(minutes=minutes))

    assert refusal.value.status_code == 400
    assert refusal.value.setting is FlowSetting.CYCLE_START_TIME
