from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from autotrading.application.orders.ports import (
    ExchangeConnection,
    OrderClockPort,
    OrderRepositoryPort,
    WaitingOrderRepositoryPort,
)
from autotrading.application.orders.sending import LimitOrderPlacing, RetriedCalls, leverage_refusal, supported_exchange
from autotrading.domain.orders.flow_order import FlowOpening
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
    position, the minutes it waits and, for an opening, the protection its executions get (R1.5.6). An order that
    follows another shares the end of its wait instead of starting one of its own (ADR
    ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti).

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
    expires_at: datetime | None = None

    @property
    def opening(self) -> FlowOpening | None:
        """The opening the order is, with the protection of its executions; none for a closing."""
        placement = self.placement
        if placement.reduce_only or self.protection is None:
            return None
        return FlowOpening(placement.coin, placement.direction, placement.amount, self.leverage, self.protection)


class PlaceWaitingOrderUseCase:
    """Puts an order of a flow on the book at the best price of its own side and remembers it as a waiting order
    (R1.5.6, ADR ordine-a-limite-in-attesa-registrato-dalla-piattaforma).

    The platform knows the order before the exchange does: an execution of it is never without its flow. The leverage
    of an opening is set first, as for an order at the market price. An order the exchange refuses because its price
    would cross the book is put back once, at the price read again; a second refusal, as any other refusal, is recorded
    as the outcome of the order and nothing goes to the market. The readings and the sending are retried after a
    temporary error, the order going again only when the exchange does not know it (ADR
    errori-temporanei-ritentati-in-ogni-passo-del-ciclo).

    The opening of a reversal whose closing still waits on the book is not sent: the closing carries it, and it goes
    once the position is closed (ADR ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti); a closing of a part
    never carries it (ADR chiusura-parziale-a-limite-seguita-per-la-sola-parte).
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
        carried = self._carried_by_closing(command)
        if carried is not None:
            return carried
        exchange = supported_exchange(self._exchanges, command.access.exchange)
        order, market = self._priced(command)
        refusal = self._leverage_refusal(exchange, command, market)
        if refusal is not None:
            return self._rejected(order, refusal)
        rejection = self._placed(exchange, command, order, market)
        if rejection is not None and rejection.crossed_book:
            order, market = self._priced(command)
            rejection = self._placed(exchange, command, order, market)
        if rejection is not None:
            return self._rejected(order, rejection)
        return order

    def _carried_by_closing(self, command: PlaceWaitingOrderCommand) -> WaitingOrder | None:
        """The closing of the flow still waiting on the asset, with the opening to send after it; None when the opening
        follows no closing.
        """
        opening, flow_id = command.opening, command.source.flow_id
        if opening is None or flow_id is None:
            return None
        closings = (
            order
            for order in self._waiting.of_account(command.account_id)
            if order.source.flow_id == flow_id
            and not order.is_opening
            and not order.closes_part
            and order.order.coin == opening.asset
        )
        closing = next(closings, None)
        if closing is None:
            return None
        self._waiting.follow_with(closing.id, opening)
        return closing.followed_by(opening)

    def _priced(self, command: PlaceWaitingOrderCommand) -> tuple[WaitingOrder, Market]:
        """The order on the book read now, with the market it is priced on: every pricing is a new order, with its own
        identifier.
        """
        placement, market = command.placement, command.market()
        if not placement.reduce_only:
            market.require_leverage(command.leverage)
        order = WaitingOrder(
            command.account_id,
            command.source,
            command.leverage,
            placement.order_on(market),
            command.expires_at or self._clock.now() + timedelta(minutes=command.wait_minutes),
            command.protection,
            closes_part=placement.closes_part,
        )
        return order, market

    @staticmethod
    def _leverage_refusal(
        exchange: ExchangeConnection, command: PlaceWaitingOrderCommand, market: Market
    ) -> Rejection | None:
        """A closing keeps the leverage of its position."""
        placement = command.placement
        if placement.reduce_only:
            return None
        return command.calls.run(
            placement.coin,
            lambda: leverage_refusal(exchange.account, command.access, market, command.leverage),
        )

    def _placed(
        self, exchange: ExchangeConnection, command: PlaceWaitingOrderCommand, order: WaitingOrder, market: Market
    ) -> Rejection | None:
        """The order remembered, then put on the book with the market it was priced on; forgotten again when the
        exchange refuses it.
        """
        self._waiting.add(order)
        placing = LimitOrderPlacing(exchange.account, command.access, order.order, market)
        rejection = command.calls.run(order.order.coin, placing.attempt)
        if rejection is not None:
            self._waiting.remove(order.id)
        return rejection

    def _rejected(self, order: WaitingOrder, rejection: Rejection) -> Order:
        rejected = Order.rejected(order.request(self._slippage), rejection)
        self._orders.add(rejected)
        return rejected
