from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from autotrading.domain.orders.client_order_id import ClientOrderId
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.order import OrderRequest, OrderSource
from autotrading.domain.orders.protection_request import ProtectionRequest
from autotrading.domain.orders.slippage import Slippage

# How the record of a cycle tells an order still on the book when the cycle ends (R1.5.6).
WAITING = "in attesa"


@dataclass(frozen=True, slots=True)
class WaitingOrder:
    """An order at limit the platform put on the exchange and follows until it is concluded (R1.5.6, ADR
    ordine-a-limite-in-attesa-registrato-dalla-piattaforma).

    What the exchange does not keep stays here: who sent it, the leverage, when its wait expires, what it executed so
    far and, for an opening, the protection its executions get.
    """

    account_id: UUID
    source: OrderSource
    leverage: int
    order: LimitOrder
    expires_at: datetime
    protection: ProtectionRequest | None = None
    filled_size: Decimal = Decimal(0)

    @property
    def id(self) -> ClientOrderId:
        return self.order.id

    @property
    def flow_id(self) -> UUID | None:
        return self.source.flow_id

    @property
    def is_opening(self) -> bool:
        return not self.order.reduce_only

    @property
    def unfilled_size(self) -> Decimal:
        return self.order.size - self.filled_size

    def filled(self, size: Decimal) -> WaitingOrder:
        """The order with what the exchange executed of it so far, read from the exchange."""
        return replace(self, filled_size=size)

    def request(self, slippage: Slippage) -> OrderRequest:
        """The request the order is recorded with once concluded, under the same identifier: the price it waited at and
        the slippage what is left of it goes to the market with.
        """
        order = self.order
        market_order = MarketOrder(
            order.coin, order.direction, order.size, slippage, reduce_only=order.reduce_only, id=order.id
        )
        return OrderRequest(self.account_id, self.source, self.leverage, market_order, limit_price=order.price)
