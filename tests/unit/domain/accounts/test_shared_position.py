from decimal import Decimal
from uuid import UUID

from autotrading.domain.accounts.position import PositionSide
from autotrading.domain.accounts.shared_position import AccountQuota, SharedPosition

FLOW = (UUID(int=1), "alfa")


def _quota(size: str) -> AccountQuota:
    return AccountQuota.of(FLOW, Decimal(size), Decimal("100"), 2)


def test_a_positive_size_makes_a_long_quota() -> None:
    assert _quota("10") == AccountQuota(UUID(int=1), "alfa", PositionSide.LONG, Decimal("10"), Decimal("100"), 2)


def test_a_negative_size_makes_a_short_quota_of_that_size() -> None:
    quota = _quota("-4")

    assert (quota.side, quota.size) == (PositionSide.SHORT, Decimal("4"))


def test_the_position_takes_side_and_size_from_the_signed_sum() -> None:
    quotas = (_quota("4"), _quota("-10"))

    position = SharedPosition.of("SOL", Decimal("-6"), quotas)

    assert position == SharedPosition("SOL", PositionSide.SHORT, Decimal("6"), quotas)


def test_quotas_that_cancel_each_other_leave_a_position_without_a_side() -> None:
    position = SharedPosition.of("SOL", Decimal("0"), (_quota("10"), _quota("-10")))

    assert (position.side, position.size) == (None, Decimal("0"))
