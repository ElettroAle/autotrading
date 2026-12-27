"""The part of a position a manual close takes, as a percentage of it (R5.4.1, ADR chiusura-parziale-in-percentuale)."""

from decimal import Decimal

import pytest

from autotrading.domain.orders.closing_share import ClosingShare
from autotrading.domain.orders.errors import ClosingPercentOutOfRangeError


def test_no_percentage_is_the_whole_position() -> None:
    share = ClosingShare.of(None)

    assert (share, share.fraction, share.is_whole) == (ClosingShare(100), Decimal(1), True)


@pytest.mark.parametrize(("percent", "fraction"), [(1, Decimal("0.01")), (50, Decimal("0.5")), (100, Decimal(1))])
def test_a_percentage_from_1_to_100_is_that_fraction_of_the_position(percent: int, fraction: Decimal) -> None:
    assert ClosingShare.of(percent).fraction == fraction


def test_a_part_of_the_position_is_not_the_whole() -> None:
    assert not ClosingShare(50).is_whole


@pytest.mark.parametrize("percent", [0, 101, 150, -1])
def test_a_percentage_outside_1_to_100_is_refused(percent: int) -> None:
    with pytest.raises(ClosingPercentOutOfRangeError) as refused:
        ClosingShare.of(percent)

    assert (str(refused.value), refused.value.status_code) == ("percentuale di chiusura da 1 a 100", 400)
