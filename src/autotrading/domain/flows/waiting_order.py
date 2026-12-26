from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from autotrading.domain.flows.operations import PURCHASE, SALE
from autotrading.domain.flows.trade_side import TradeSide

OPENING = "apertura"
CLOSING = "chiusura"
ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class FlowWaitingOrder:
    """An order at limit of a flow still waiting on the exchange, as its state shows it (R1.5.6, R1.6.1).

    The side is the one of the position the order opens or closes. Until it is executed an opening is no position on
    the exchange: the margin of what is left of it is committed all the same, and the platform adds it of its own (ADR
    ordine-a-limite-in-attesa-registrato-dalla-piattaforma).
    """

    asset: str
    side: TradeSide
    opening: bool
    price: Decimal
    size: Decimal
    filled_size: Decimal
    leverage: int
    expires_at: datetime

    @property
    def order_side(self) -> str:
        """Opening a long buys and closing it sells; the other way round for a short."""
        return PURCHASE if (self.side is TradeSide.LONG) == self.opening else SALE

    @property
    def kind(self) -> str:
        return OPENING if self.opening else CLOSING

    @property
    def committed_value(self) -> Decimal:
        """The value of what is left to execute of an opening; a closing commits nothing."""
        return (self.size - self.filled_size) * self.price if self.opening else ZERO

    @property
    def committed_margin(self) -> Decimal:
        return self.committed_value / self.leverage
