from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import TypeGuard

from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.funding_rate import HourlyFundingRate
from autotrading.domain.orders.held_position import HeldPosition

ONE = Decimal(1)


@dataclass(frozen=True, slots=True)
class SimulatedPosition:
    """A position the simulated exchange holds, with isolated margin like every position of the platform (ADR 0095).

    The maintenance rate is the share of the value the margin must keep: below it the position is liquidated (R6.3.2).
    The funding of every hour up to its last one settled is paid: at the opening, the instant it opened at (R6.3.5, ADR
    funding-orario-del-conto-simulato-dai-tassi-reali).
    """

    coin: str
    direction: Direction
    size: Decimal
    leverage: int
    entry_price: Decimal
    margin: Decimal
    maintenance_rate: Decimal
    # The last price the simulation read for the asset: what the account shows the position at.
    mark_price: Decimal | None = None
    funded_until: datetime = field(kw_only=True)

    @property
    def mark(self) -> Decimal:
        return self.entry_price if self.mark_price is None else self.mark_price

    @property
    def signed_size(self) -> Decimal:
        return self.size if self.direction is Direction.LONG else -self.size

    @property
    def liquidation_price(self) -> Decimal:
        """Where the margin plus the unrealized PnL equals the maintenance margin at that price."""
        if self.direction is Direction.LONG:
            return (self.entry_price - self.margin / self.size) / (ONE - self.maintenance_rate)
        return (self.entry_price + self.margin / self.size) / (ONE + self.maintenance_rate)

    @property
    def held(self) -> HeldPosition:
        return HeldPosition(self.coin, self.direction, self.size, self.leverage, self.entry_price)

    def unrealized_pnl(self, price: Decimal) -> Decimal:
        return (price - self.entry_price) * self.signed_size

    def funding(self, rate: Decimal, price: Decimal) -> Decimal:
        """What the position receives at a turn of the hour, negative when it pays: the longs pay the shorts a positive
        rate on the value of the position at the price.
        """
        return -self.signed_size * price * rate

    def due(self, rates: Iterable[HourlyFundingRate]) -> tuple[HourlyFundingRate, ...]:
        """The rates published after the last hour settled, the oldest first."""
        return tuple(sorted((rate for rate in rates if rate.paid_at > self.funded_until), key=_published_at))

    def liquidated_at(self, price: Decimal) -> bool:
        if self.direction is Direction.LONG:
            return price <= self.liquidation_price
        return price >= self.liquidation_price


def reducible(held: SimulatedPosition | None, direction: Direction) -> TypeGuard[SimulatedPosition]:
    """Whether an order that only reduces a position of the direction has one to reduce."""
    return held is not None and held.direction is direction


def _published_at(rate: HourlyFundingRate) -> datetime:
    return rate.paid_at
