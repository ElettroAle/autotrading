from dataclasses import dataclass
from decimal import Decimal

# The name the agent reads the open interest by.
OPEN_INTEREST = "open_interest"


@dataclass(frozen=True, slots=True)
class MarketSnapshot:
    """The current values of an asset on the exchange: mark price, mid price, open interest, funding rate (R1.3.3)."""

    price: Decimal
    mid: Decimal
    open_interest: Decimal
    funding_rate: Decimal
