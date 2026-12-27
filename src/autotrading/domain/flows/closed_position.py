from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum

from autotrading.domain.flows.errors import InvalidClosedPositionError
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.tenancy.tenant_id import TenantId
from autotrading.domain.tenancy.tenant_owned import TenantOwned

PERCENT = Decimal(100)


class CloseReason(StrEnum):
    """Why a position of a flow was closed (R1.7.2, R3.1.2)."""

    AGENT = "decisione dell'agente"
    # The agent closed it to open the opposite side in the same cycle (R1.4.10).
    REVERSAL = "inversione"
    MANUAL = "comando manuale"
    FLOW_STOP = "stop del flusso"
    ACCOUNT_REMOVAL = "rimozione del conto"
    # Liquidations included: the platform sees the position gone without having closed it.
    OUTSIDE_PLATFORM = "chiusa fuori dalla piattaforma"
    # The protections on the exchange: executed at their price, or a stop loss the exchange refused (R3.1.2).
    STOP_LOSS = "stop loss"
    TAKE_PROFIT = "take profit"
    PROTECTION_MISSING = "stop loss non piazzato"
    CASH_OUT = "incasso"
    # Every flow of the scope closes and pauses at once (R3.2.3).
    EMERGENCY = "chiusura di emergenza"
    # The exchange closed the position for lack of margin, as its execution says: told as such (R3.5.1), while the
    # history keeps it as a closing outside the platform (R1.7.2).
    LIQUIDATION = "liquidazione"
    # The asset left the automatic universe of the flow while the position was open (R7.2.4).
    UNIVERSE_EXIT = "uscito dall'universo"

    @property
    def told_on_its_own(self) -> bool:
        """Whether the closing is told to the user by itself: the closings of an emergency are told all together by the
        notification of the emergency closing (R3.5.1).
        """
        return self is not CloseReason.EMERGENCY


@dataclass(frozen=True, slots=True)
class PositionEnd:
    """One end of a position: price and instant, and the cycle that produced it, when a cycle did."""

    price: Decimal
    at: datetime
    cycle: datetime | None = None


@dataclass(frozen=True, slots=True)
class ClosedPosition(TenantOwned):
    """A position of a flow, closed, with its result (R1.7.2).

    The result is the one the exchange reported for the closing, when it reported one, so the history and the
    notification of the closing show the same PnL (ADR 0070).
    """

    tenant_id: TenantId
    flow_id: FlowId
    asset: str
    side: TradeSide
    leverage: int
    margin: Decimal
    opening: PositionEnd
    closing: PositionEnd
    fees: Decimal
    reason: CloseReason
    realized_pnl: Decimal | None = None

    def __post_init__(self) -> None:
        ends = (self.opening, self.closing)
        if self.leverage < 1 or self.margin <= 0 or self.fees < 0:
            raise InvalidClosedPositionError
        if any(end.price <= 0 or end.at.tzinfo is None for end in ends):
            raise InvalidClosedPositionError
        if self.closing.at < self.opening.at:
            raise InvalidClosedPositionError

    @property
    def duration(self) -> timedelta:
        return self.closing.at - self.opening.at

    @property
    def pnl(self) -> Decimal:
        """The result the exchange reported, or else the price move on the value the margin held with the leverage.

        Both before the fees.
        """
        if self.realized_pnl is not None:
            return self.realized_pnl
        move = (self.closing.price - self.opening.price) / self.opening.price
        sign = 1 if self.side is TradeSide.LONG else -1
        return self.margin * self.leverage * move * sign

    @property
    def net_pnl(self) -> Decimal:
        """The result after the fees: what decides whether the position was won, lost or even (R2.2.6)."""
        return self.pnl - self.fees

    @property
    def pnl_percent_of_margin(self) -> Decimal:
        return self.pnl / self.margin * PERCENT
