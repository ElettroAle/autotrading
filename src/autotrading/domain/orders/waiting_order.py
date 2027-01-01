from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from autotrading.domain.orders.client_order_id import ClientOrderId
from autotrading.domain.orders.execution import Execution
from autotrading.domain.orders.flow_order import FlowOpening
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.order import Order, OrderRequest, OrderSource
from autotrading.domain.orders.protection_request import ProtectionRequest
from autotrading.domain.orders.slippage import Slippage

# How the record of a cycle tells an order still on the book when the cycle ends (R1.5.6).
WAITING = "in attesa"


@dataclass(frozen=True, slots=True)
class WaitingOrder:
    """An order at limit the platform put on the exchange and follows until it is concluded (R1.5.6, ADR
    ordine-a-limite-in-attesa-registrato-dalla-piattaforma).

    What the exchange does not keep stays here: who sent it, the leverage, when its wait expires, what it executed so
    far and, for an opening, the protection its executions get. The closing of a reversal carries the opening on the
    opposite side that follows it once the position is closed (ADR
    ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti). A closing of a part of the position says so: it never
    closes the position by itself (Bug 869, ADR chiusura-parziale-a-limite-seguita-per-la-sola-parte).
    """

    account_id: UUID
    source: OrderSource
    leverage: int
    order: LimitOrder
    expires_at: datetime
    protection: ProtectionRequest | None = None
    filled_size: Decimal = Decimal(0)
    following: FlowOpening | None = None
    closes_part: bool = False

    @property
    def id(self) -> ClientOrderId:
        return self.order.id

    @property
    def flow_id(self) -> UUID | None:
        return self.source.flow_id

    @property
    def is_opening(self) -> bool:
        return not self.order.closes

    @property
    def unfilled_size(self) -> Decimal:
        return self.order.size - self.filled_size

    def filled(self, size: Decimal) -> WaitingOrder:
        """The order with what the exchange executed of it so far, read from the exchange."""
        return replace(self, filled_size=size)

    def followed_by(self, opening: FlowOpening) -> WaitingOrder:
        """The closing with the opening on the opposite side that goes once it is executed for the whole."""
        return replace(self, following=opening)

    def expired_at(self, now: datetime) -> bool:
        return now >= self.expires_at

    def left_after(self, execution: Execution | None) -> Decimal:
        """What the exchange has still to execute of the order, after what it read of it now."""
        return self.order.size if execution is None else self.order.size - execution.filled_size

    def has_new_executions(self, execution: Execution | None) -> bool:
        return execution is not None and execution.filled_size > self.filled_size

    @property
    def protected_opening(self) -> FlowOpening | None:
        """The opening whose executions the protection of the order covers, sized as the order; none for a closing."""
        if self.protection is None:
            return None
        order = self.order
        return FlowOpening(order.coin, order.direction, order.value, self.leverage, self.protection)

    def concluded(self, slippage: Slippage, execution: Execution | None) -> Order:
        """The order as it is recorded once it waits no longer: with what the exchange executed of it at its price, or
        cancelled when it executed nothing.
        """
        request = self.request(slippage)
        return Order.cancelled(request) if execution is None else Order.executed(request, execution)

    def request(self, slippage: Slippage) -> OrderRequest:
        """The request the order is recorded with once concluded, under the same identifier: the price it waited at and
        the slippage what is left of it goes to the market with.
        """
        order = self.order
        market_order = MarketOrder(
            order.coin,
            order.direction,
            order.size,
            slippage,
            reduce_only=order.reduce_only,
            id=order.id,
            quota_entry_price=order.quota_entry_price,
        )
        return OrderRequest(self.account_id, self.source, self.leverage, market_order, limit_price=order.price)
