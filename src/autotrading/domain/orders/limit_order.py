from dataclasses import dataclass, field
from decimal import Decimal

from autotrading.domain.orders.client_order_id import ClientOrderId
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.execution import Execution
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.market_order import closes_position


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
    # Only for the closing of a quota, as for an order at the market price (R1.1.10).
    quota_entry_price: Decimal | None = None

    @property
    def closes(self) -> bool:
        return closes_position(self.reduce_only, self.quota_entry_price)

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
    quota_entry_price: Decimal | None = None

    @property
    def closes(self) -> bool:
        return closes_position(self.reduce_only, self.quota_entry_price)

    @classmethod
    def opening(cls, coin: str, direction: Direction, value: Decimal) -> LimitPlacement:
        return cls(coin, direction, value, reduce_only=False)

    @classmethod
    def closing(cls, position: HeldPosition, size: Decimal | None = None) -> LimitPlacement:
        """The position, whole unless a smaller size is given, reduce only: the order can never open the opposite side
        (R5.4.1). A quota closes on the opposite side, not reduce only (R1.1.10)."""
        amount = position.size if size is None else size
        closes_part = size is not None and position.takes_part(size)
        if position.quota:
            opposite, entry = position.direction.opposite, position.entry_price
            return cls(
                position.coin,
                opposite,
                amount,
                reduce_only=False,
                closes_part=closes_part,
                quota_entry_price=entry,
            )
        return cls(position.coin, position.direction, amount, reduce_only=True, closes_part=closes_part)

    def order_on(self, market: Market) -> LimitOrder:
        """The order at the best price of its own side of the book; an opening is sized on that price."""
        price = market.limit_price(is_buy=self.direction.buys(reduce_only=self.reduce_only))
        size = self.amount if self.closes else market.size_at(self.amount, price)
        return LimitOrder(
            self.coin,
            self.direction,
            size,
            price,
            reduce_only=self.reduce_only,
            quota_entry_price=self.quota_entry_price,
        )
