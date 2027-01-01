from decimal import Decimal
from uuid import UUID

import pytest

from autotrading.domain.orders.protection_kind import ProtectionKind
from autotrading.domain.orders.quota_protection import ProtectedQuota, QuotaLevel, covered_sizes

ALFA, BETA, GAMMA = (UUID(int=number) for number in (1, 2, 3))
STOP, TAKE_PROFIT = ProtectionKind.STOP_LOSS, ProtectionKind.TAKE_PROFIT


def quota(flow_id: UUID, size: int, price: int, kind: ProtectionKind = STOP) -> ProtectedQuota:
    return ProtectedQuota(QuotaLevel(flow_id, kind, Decimal(price)), Decimal(size))


def test_the_quotas_along_the_position_are_covered_up_to_it_the_closest_stop_first() -> None:
    quotas = (quota(ALFA, 10, 80), quota(BETA, 5, 90), quota(GAMMA, -8, 130))

    assert covered_sizes(quotas, Decimal(7)) == {BETA: Decimal(5), ALFA: Decimal(2)}


def test_a_position_to_the_downside_covers_the_short_quotas_the_lowest_stop_first() -> None:
    quotas = (quota(ALFA, -10, 130), quota(BETA, -5, 110), quota(GAMMA, 8, 80))

    assert covered_sizes(quotas, Decimal(-7)) == {BETA: Decimal(5), ALFA: Decimal(2)}


@pytest.mark.parametrize(
    ("net", "closest"),
    [(Decimal(4), ALFA), (Decimal(-4), BETA)],
    ids=["long: lowest target", "short: highest target"],
)
def test_the_closest_take_profit_is_covered_first(net: Decimal, closest: UUID) -> None:
    sign = 1 if net > 0 else -1
    levels = (120, 150) if net > 0 else (60, 70)
    quotas = (
        quota(ALFA, 4 * sign, levels[0], TAKE_PROFIT),
        quota(BETA, 4 * sign, levels[1], TAKE_PROFIT),
    )

    assert covered_sizes(quotas, net) == {closest: Decimal(4)}


def test_quotas_that_cancel_each_other_out_are_not_covered() -> None:
    assert covered_sizes((quota(ALFA, 10, 80), quota(BETA, -10, 130)), Decimal(0)) == {}
