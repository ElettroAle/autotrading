from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal

from autotrading.domain.orders.client_order_id import ClientOrderId
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.simulation.simulated_position import SimulatedPosition, reducible
from autotrading.domain.orders.traded_range import TradedRange

ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class SimulatedLimitOrder:
    """An order at limit waiting on the simulated exchange (R6.3.4): what was asked, the leverage and the rules of the
    market it was accepted with, the instant it was sent at and the instant up to which the real trades were already
    looked at (ADR ordini-a-limite-del-simulato-eseguiti-sugli-scambi-reali).
    """

    order: LimitOrder
    leverage: int
    # The share of its value the order pays when it is executed: the fee of who adds liquidity on its market.
    fee_rate: Decimal
    max_leverage: int
    placed_at: datetime
    watched_until: datetime

    @property
    def id(self) -> ClientOrderId:
        return self.order.id

    @property
    def coin(self) -> str:
        return self.order.coin

    @property
    def committed_margin(self) -> Decimal:
        """The margin the order keeps from the others while it waits; an order that only reduces a position commits
        none.
        """
        return ZERO if self.order.reduce_only else self.order.value / self.leverage

    def reached_by(self, traded: TradedRange) -> bool:
        """Whether a real trade not looked at yet went beyond the price of the order."""
        return traded.went_beyond(self.order.price, is_buy=self.order.is_buy, since=self.watched_until)

    def watched(self, traded: TradedRange) -> SimulatedLimitOrder:
        """The order with the real trades looked at up to where their reading is complete, never back."""
        return replace(self, watched_until=max(self.watched_until, traded.until))

    def has_nothing_to_reduce(self, held: SimulatedPosition | None) -> bool:
        """Whether the order only reduces a position that is no longer there."""
        return self.order.reduce_only and not reducible(held, self.order.direction)
