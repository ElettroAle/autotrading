from dataclasses import dataclass, field
from decimal import Decimal

from autotrading.domain.orders.client_order_id import ClientOrderId
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.execution import Execution
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.market import Market


@dataclass(frozen=True, slots=True)
class LimitOrder:
    """An order that waits on the book at its price, as it is sent to the exchange: it never chases the book and is
    executed only by who takes the liquidity it adds (R1.5.6).
    """

    coin: str
    direction: Direction
    size: Decimal
    price: Decimal
    reduce_only: bool = False
    id: ClientOrderId = field(default_factory=ClientOrderId.new)

    @property
    def is_buy(self) -> bool:
        return self.direction.buys(reduce_only=self.reduce_only)

    @property
    def value(self) -> Decimal:
        return self.size * self.price


@dataclass(frozen=True, slots=True)
class LimitOrderState:
    """An order at limit as the exchange shows it now: what it executed of it so far, if anything, and whether the rest
    still waits on the book (R1.5.6).
    """

    execution: Execution | None
    resting: bool


@dataclass(frozen=True, slots=True)
class LimitPlacement:
    """What a flow puts on the book before its price is read: an opening, measured by its value, or the closing of a
    position, whole or a part of it, measured by its size. The order comes from the market read at the moment it is
    sent, and again when it is put back (R1.5.6). A closing of a part says so: its rest closes only the part (Bug 869,
    ADR chiusura-parziale-a-limite-seguita-per-la-sola-parte).
    """

    coin: str
    direction: Direction
    amount: Decimal
    reduce_only: bool
    closes_part: bool = False

    @classmethod
    def opening(cls, coin: str, direction: Direction, value: Decimal) -> LimitPlacement:
        return cls(coin, direction, value, reduce_only=False)

    @classmethod
    def closing(cls, position: HeldPosition, size: Decimal | None = None) -> LimitPlacement:
        """The position, whole unless a smaller size is given, reduce only: the order can never open the opposite side
        (R5.4.1)."""
        if size is None:
            return cls(position.coin, position.direction, position.size, reduce_only=True)
        return cls(position.coin, position.direction, size, reduce_only=True, closes_part=position.takes_part(size))

    def order_on(self, market: Market) -> LimitOrder:
        """The order at the best price of its own side of the book; an opening is sized on that price."""
        price = market.limit_price(is_buy=self.direction.buys(reduce_only=self.reduce_only))
        size = self.amount if self.reduce_only else market.size_at(self.amount, price)
        return LimitOrder(self.coin, self.direction, size, price, reduce_only=self.reduce_only)
