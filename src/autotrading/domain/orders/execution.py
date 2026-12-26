from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from autotrading.domain.orders.errors import EmptyExecutionError


@dataclass(frozen=True, slots=True)
class Execution:
    """What the exchange actually executed, read from its fills: never what was expected (R0.3.4)."""

    filled_size: Decimal
    average_price: Decimal
    fee: Decimal
    realized_pnl: Decimal
    executed_at: datetime

    def __post_init__(self) -> None:
        if self.filled_size <= 0:
            raise EmptyExecutionError

    @property
    def value(self) -> Decimal:
        """What the execution put on the market: its size at its average price."""
        return self.filled_size * self.average_price

    def joined_with(self, later: Execution) -> Execution:
        """The two parts of one order as a single execution: the price is their average by size, fees and result add
        up, and the instant is the one the order was last executed at (R1.5.6).
        """
        size = self.filled_size + later.filled_size
        return Execution(
            size,
            (self.value + later.value) / size,
            self.fee + later.fee,
            self.realized_pnl + later.realized_pnl,
            max(self.executed_at, later.executed_at),
        )
