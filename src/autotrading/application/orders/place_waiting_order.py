from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from autotrading.application.orders.ports import (
    ExchangeConnection,
    OrderClockPort,
    OrderRepositoryPort,
    WaitingOrderRepositoryPort,
)
from autotrading.application.orders.sending import LimitOrderPlacing, RetriedCalls, leverage_refusal, supported_exchange
from autotrading.domain.orders.limit_order import LimitPlacement
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.order import Order, OrderSource
from autotrading.domain.orders.protection_request import ProtectionRequest
from autotrading.domain.orders.rejection import Rejection
from autotrading.domain.orders.slippage import Slippage
from autotrading.domain.orders.trading_access import TradingAccess
from autotrading.domain.orders.waiting_order import WaitingOrder


@dataclass(frozen=True, slots=True)
class PlaceWaitingOrderCommand:
    """An opening or a closing a flow sends at limit: what to put on the book, for whom, with the leverage of its
    position, the minutes it waits and, for an opening, the protection its executions get (R1.5.6).

    The market of the asset with its order book comes from who sends the order, read anew at every call: the order
    book is asked only where an order is about to be sent (ADR
    prezzo-di-esecuzione-del-simulato-dal-libro-ordini-reale).
    """

    access: TradingAccess
    account_id: UUID
    source: OrderSource
    leverage: int
    placement: LimitPlacement
    wait_minutes: int
    protection: ProtectionRequest | None
    calls: RetriedCalls
    market: Callable[[], Market]


class PlaceWaitingOrderUseCase:
    """Puts an order of a flow on the book at the best price of its own side and remembers it as a waiting order
    (R1.5.6, ADR ordine-a-limite-in-attesa-registrato-dalla-piattaforma).

    The platform knows the order before the exchange does: an execution of it is never without its flow. The leverage
    of an opening is set first, as for an order at the market price. An order the exchange refuses because its price
    would cross the book is put back once, at the price read again; a second refusal, as any other refusal, is recorded
    as the outcome of the order and nothing goes to the market. The readings and the sending are retried after a
    temporary error, the order going again only when the exchange does not know it (ADR
    errori-temporanei-ritentati-in-ogni-passo-del-ciclo).
    """

    def __init__(
        self,
        exchanges: Mapping[str, ExchangeConnection],
        waiting: WaitingOrderRepositoryPort,
        orders: OrderRepositoryPort,
        slippage: Slippage,
        clock: OrderClockPort,
    ) -> None:
        self._exchanges = exchanges
        self._waiting = waiting
        self._orders = orders
        self._slippage = slippage
        self._clock = clock

    def execute(self, command: PlaceWaitingOrderCommand) -> WaitingOrder | Order:
        exchange = supported_exchange(self._exchanges, command.access.exchange)
        order = self._priced(command)
        refusal = self._leverage_refusal(exchange, command)
        if refusal is not None:
            return self._rejected(order, refusal)
        rejection = self._placed(exchange, command, order)
        if rejection is not None and rejection.crossed_book:
            order = self._priced(command)
            rejection = self._placed(exchange, command, order)
        if rejection is not None:
            return self._rejected(order, rejection)
        return order

    def _priced(self, command: PlaceWaitingOrderCommand) -> WaitingOrder:
        """The order on the book read now: every pricing is a new order, with its own identifier."""
        placement, market = command.placement, command.market()
        if not placement.reduce_only:
            market.require_leverage(command.leverage)
        return WaitingOrder(
            command.account_id,
            command.source,
            command.leverage,
            placement.order_on(market),
            self._clock.now() + timedelta(minutes=command.wait_minutes),
            command.protection,
        )

    @staticmethod
    def _leverage_refusal(exchange: ExchangeConnection, command: PlaceWaitingOrderCommand) -> Rejection | None:
        """A closing keeps the leverage of its position."""
        placement = command.placement
        if placement.reduce_only:
            return None
        return command.calls.run(
            placement.coin,
            lambda: leverage_refusal(exchange.account, command.access, placement.coin, command.leverage),
        )

    def _placed(
        self, exchange: ExchangeConnection, command: PlaceWaitingOrderCommand, order: WaitingOrder
    ) -> Rejection | None:
        """The order remembered, then put on the book; forgotten again when the exchange refuses it."""
        self._waiting.add(order)
        placing = LimitOrderPlacing(exchange.account, command.access, order.order)
        rejection = command.calls.run(order.order.coin, placing.attempt)
        if rejection is not None:
            self._waiting.remove(order.id)
        return rejection

    def _rejected(self, order: WaitingOrder, rejection: Rejection) -> Order:
        rejected = Order.rejected(order.request(self._slippage), rejection)
        self._orders.add(rejected)
        return rejected
