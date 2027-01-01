"""Which quotas of a shared asset have their protection on the exchange, and for which quantity (R1.1.10, ADR
stop-delle-quote-sull-exchange-e-sorvegliati).
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.protection_kind import ProtectionKind

ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class QuotaLevel:
    """The level a quota asks to be protected at: the flow, the kind and the price."""

    flow_id: UUID
    kind: ProtectionKind
    price: Decimal


@dataclass(frozen=True, slots=True)
class ProtectedQuota:
    """The level of a quota with its size, signed: positive for a long one."""

    level: QuotaLevel
    size: Decimal


def covered_sizes(quotas: Iterable[ProtectedQuota], net: Decimal) -> dict[UUID, Decimal]:
    """The quantity of each quota of one kind of protection that waits on the exchange, given the net position of the
    account, signed: the quotas in its direction, the level closest to the price first, each up to what of the net
    position is left. The quotas against it, and what is not covered, the platform watches.
    """
    direction = Direction.of_size(net)
    along = [quota for quota in quotas if quota.size * net > 0]
    remaining = abs(net)
    covered: dict[UUID, Decimal] = {}
    for quota in sorted(along, key=lambda each: _distance(each.level, direction)):
        size = min(abs(quota.size), remaining)
        if size <= 0:
            break
        covered[quota.level.flow_id] = size
        remaining -= size
    return covered


def _distance(level: QuotaLevel, direction: Direction) -> Decimal:
    """Orders the levels of one kind, all on the same side of the price, the closest to it first: a stop loss lies
    below a long position, a take profit above it, and the opposite for a short one.
    """
    below = (direction is Direction.LONG) == (level.kind is ProtectionKind.STOP_LOSS)
    return -level.price if below else level.price
