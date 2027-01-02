"""The tolerance of a punctual cycle, which the delay of a cycle and the data of a past instant share (R1.2.1)."""

from datetime import UTC, datetime, timedelta

from autotrading.domain.flows.cycle_schedule import delay_seconds
from autotrading.domain.punctuality import PUNCTUALITY


def test_a_cycle_is_punctual_within_a_minute_of_its_instant() -> None:
    planned = datetime(2026, 10, 1, tzinfo=UTC)

    assert timedelta(seconds=60) == PUNCTUALITY
    assert delay_seconds(planned, planned + PUNCTUALITY) is None
    assert delay_seconds(planned, planned + PUNCTUALITY + timedelta(seconds=1)) == 61
