from datetime import UTC, datetime, timedelta, timezone

import pytest

from autotrading.domain.orders.funding_rate import hour_turned

NOON = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("since", "now"),
    [
        (NOON + timedelta(minutes=20), NOON + timedelta(hours=1)),
        (NOON + timedelta(milliseconds=49), NOON + timedelta(hours=1, seconds=30)),
        (NOON - timedelta(hours=3), NOON),
    ],
)
def test_an_hour_turned_once_the_next_whole_hour_after_the_instant_began(since: datetime, now: datetime) -> None:
    assert hour_turned(since, now)


@pytest.mark.parametrize(
    ("since", "now"),
    [
        (NOON + timedelta(minutes=20), NOON + timedelta(minutes=59, seconds=59)),
        (NOON, NOON + timedelta(minutes=59)),
        (NOON + timedelta(milliseconds=49), NOON + timedelta(minutes=1)),
    ],
)
def test_no_hour_turned_within_the_hour_of_the_instant(since: datetime, now: datetime) -> None:
    assert not hour_turned(since, now)


def test_the_hour_is_the_one_of_the_real_market_whatever_the_zone_of_the_instant() -> None:
    half_past_in_india = (NOON + timedelta(minutes=40)).astimezone(timezone(timedelta(hours=5, minutes=30)))

    assert not hour_turned(half_past_in_india, NOON + timedelta(minutes=59))
    assert hour_turned(half_past_in_india, NOON + timedelta(hours=1))
