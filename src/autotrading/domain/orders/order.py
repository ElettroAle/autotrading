from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from autotrading.domain.orders.client_order_id import ClientOrderId
from autotrading.domain.orders.errors import CycleOrderClosesFlowError
from autotrading.domain.orders.execution import Execution
from autotrading.domain.orders.flow_link import FlowLink
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.rejection import Rejection


class OrderOrigin(StrEnum):
    VERIFICATION = "procedura di verifica"
    MANUAL = "comando manuale"
    FLOW = "flusso"


class OrderStatus(StrEnum):
    FILLED = "eseguito"
    PARTIALLY_FILLED = "eseguito in parte"
    REJECTED = "rifiutato"
    # An order at limit cancelled before the exchange executed any of it (R1.5.6).
    CANCELLED = "annullato"
    UNKNOWN = "esito sconosciuto"


@dataclass(frozen=True, slots=True)
class OrderSource:
    """Who generated the order: the procedure, a flow with its cycle and decision, or a user with a manual command.

    A command that closes the positions of a flow (stop, cash-out, emergency) is the user's and carries the flow it
    closes, so its executions belong to that flow whatever flow holds the asset later (ADR
    chiusure-dei-flussi-con-il-flusso-nell-ordine).
    """

    origin: OrderOrigin
    user_id: str | None = None
    flow: FlowLink | None = None
    closing_flow_id: UUID | None = None

    def __post_init__(self) -> None:
        if self.flow is not None and self.closing_flow_id is not None:
            raise CycleOrderClosesFlowError

    @property
    def flow_id(self) -> UUID | None:
        """The flow the order belongs to: the one of its cycle, the one it closes, or none."""
        if self.flow is not None:
            return self.flow.flow_id
        return self.closing_flow_id


@dataclass(frozen=True, slots=True)
class OrderRequest:
    """What the platform asks of an account, before the exchange answers.

    An order sent at limit carries the price it waited at; an order at the market price has none (R1.5.6).
    """

    account_id: UUID
    source: OrderSource
    leverage: int
    market_order: MarketOrder
    limit_price: Decimal | None = None


@dataclass(frozen=True, slots=True)
class Order:
    """An order as it is recorded: the request and the outcome the exchange gave it."""

    request: OrderRequest
    status: OrderStatus
    execution: Execution | None = None
    rejection: Rejection | None = None

    @classmethod
    def executed(cls, request: OrderRequest, execution: Execution) -> Order:
        whole = execution.filled_size >= request.market_order.size
        return cls(request, OrderStatus.FILLED if whole else OrderStatus.PARTIALLY_FILLED, execution=execution)

    @classmethod
    def rejected(cls, request: OrderRequest, rejection: Rejection) -> Order:
        return cls(request, OrderStatus.REJECTED, rejection=rejection)

    @classmethod
    def unknown(cls, request: OrderRequest) -> Order:
        return cls(request, OrderStatus.UNKNOWN)

    @classmethod
    def cancelled(cls, request: OrderRequest) -> Order:
        return cls(request, OrderStatus.CANCELLED)

    @property
    def id(self) -> ClientOrderId:
        return self.request.market_order.id

    @property
    def flow_execution(self) -> Execution | None:
        """What was executed, as the flow of the order reads it."""
        if self.execution is None:
            return None
        return self.request.market_order.flow_execution(self.execution)
