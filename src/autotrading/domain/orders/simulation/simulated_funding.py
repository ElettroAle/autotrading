from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class SimulatedFunding:
    """A funding payment the simulated exchange settled on an open position at the turn of an hour, at the instant of
    the rate it applied: positive when the account receives it (R6.3.5).
    """

    coin: str
    amount: Decimal
    paid_at: datetime
