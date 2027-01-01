from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from autotrading.domain.accounts.position import PositionSide

ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class AccountQuota:
    """The quota of a flow on an asset its account shares among flows (R1.1.10)."""

    flow_id: UUID
    flow_name: str
    side: PositionSide
    size: Decimal
    entry_price: Decimal
    leverage: int

    @classmethod
    def of(cls, flow: tuple[UUID, str], size: Decimal, entry_price: Decimal, leverage: int) -> AccountQuota:
        """From the signed size, positive for a long quota."""
        flow_id, flow_name = flow
        return cls(flow_id, flow_name, _side_of(size), abs(size), entry_price, leverage)


@dataclass(frozen=True, slots=True)
class SharedPosition:
    """The one position the exchange keeps on a shared asset, without a side when the quotas cancel each other out,
    and the quotas that make it (R1.1.10).
    """

    asset: str
    side: PositionSide | None
    size: Decimal
    quotas: tuple[AccountQuota, ...]

    @classmethod
    def of(cls, asset: str, size: Decimal, quotas: tuple[AccountQuota, ...]) -> SharedPosition:
        """From the signed size, the sum of the quotas."""
        return cls(asset, _side_of(size) if size != ZERO else None, abs(size), quotas)


def _side_of(size: Decimal) -> PositionSide:
    return PositionSide.LONG if size > ZERO else PositionSide.SHORT
