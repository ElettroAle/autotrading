from dataclasses import dataclass, field, replace
from decimal import Decimal

from autotrading.domain.orders.client_order_id import ClientOrderId
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.execution import Execution
from autotrading.domain.orders.slippage import Slippage


def closes_position(reduce_only: bool, quota_entry_price: Decimal | None) -> bool:
    """Whether an order closes: reduce only, or the closing of the quota of a flow on a shared asset (R1.1.10)."""
    return reduce_only or quota_entry_price is not None


@dataclass(frozen=True, slots=True)
class MarketOrder:
    """An order at the market price within the slippage, as it is sent to the exchange."""

    coin: str
    direction: Direction
    size: Decimal
    slippage: Slippage
    reduce_only: bool = False
    id: ClientOrderId = field(default_factory=ClientOrderId.new)
    # Only for the closing of the quota of a flow on a shared asset, where the entry price of the quota is what its PnL
    # is measured from. Such a closing is not reduce only, as it may turn the net position of the account, so its
    # direction is the side it goes to, opposite to the quota (R1.1.10).
    quota_entry_price: Decimal | None = None

    @classmethod
    def opening(cls, coin: str, direction: Direction, size: Decimal, slippage: Slippage) -> MarketOrder:
        return cls(coin, direction, size, slippage)

    @property
    def closes(self) -> bool:
        """Whether the order closes a position of who sends it, on the exchange or a quota of it."""
        return closes_position(self.reduce_only, self.quota_entry_price)

    def flow_execution(self, execution: Execution) -> Execution:
        """The execution as the flow that sent the order reads it: the closing of a quota realizes its PnL on the
        entry price of the quota, not what the exchange realized on the net position (R1.1.10).
        """
        if self.quota_entry_price is None:
            return execution
        gain = (execution.average_price - self.quota_entry_price) * execution.filled_size
        return replace(execution, realized_pnl=gain if self.direction is Direction.SHORT else -gain)

    @property
    def is_buy(self) -> bool:
        return self.direction.buys(reduce_only=self.reduce_only)
