import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from autotrading.application.orders.align_quota_protections import (
    AlignQuotaProtectionsCommand,
    AlignQuotaProtectionsUseCase,
)
from autotrading.application.orders.cancel_protections import CancelProtectionsCommand, CancelProtectionsUseCase
from autotrading.application.orders.open_trading_access import OpenTradingAccessCommand, OpenTradingAccessUseCase
from autotrading.application.orders.place_waiting_order import PlaceWaitingOrderCommand, PlaceWaitingOrderUseCase
from autotrading.application.orders.ports import ExchangeConnection, OrderRepositoryPort, SendingRetryPort
from autotrading.application.orders.protect_flow_position import ProtectFlowPositionCommand, ProtectFlowPositionUseCase
from autotrading.application.orders.sending import OrderSending, RetriedCalls, leverage_refusal, supported_exchange
from autotrading.application.orders.shared_assets import SharedAssets
from autotrading.application.orders.update_flow_protection import (
    UpdateFlowProtectionCommand,
    UpdateFlowProtectionUseCase,
)
from autotrading.domain.orders.client_order_id import ClientOrderId
from autotrading.domain.orders.execution import Execution
from autotrading.domain.orders.failed_order_attempt import FailedOrderAttempt
from autotrading.domain.orders.flow_link import FlowLink
from autotrading.domain.orders.flow_order import FlowClosing, FlowOpening, FlowOrder, FlowUpdate, in_sending_order
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.limit_order import LimitPlacement
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.order import Order, OrderOrigin, OrderRequest, OrderSource
from autotrading.domain.orders.protection_note import ProtectionNote
from autotrading.domain.orders.protection_request import ProtectionRequest
from autotrading.domain.orders.slippage import Slippage
from autotrading.domain.orders.trading_access import TradingAccess
from autotrading.domain.orders.waiting_order import WaitingOrder

operations = logging.getLogger("autotrading.orders")


@dataclass(frozen=True, slots=True)
class ExecuteFlowOrdersCommand:
    """The orders a cycle of a flow got through the risk check, for the account of the flow, and how the flow sends
    the openings and the closings of its agent: at limit, waiting so many minutes, or at the market price when it has
    no wait (R1.5.6). An order at limit that follows another waits until the instant the wait of that one ends (ADR
    ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti).
    """

    account_id: UUID
    flow_id: UUID
    planned_at: datetime
    orders: tuple[FlowOrder, ...]
    limit_wait_minutes: int | None = None
    limit_expires_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class FlowOrdersOutcome:
    """The orders sent, in their sending order, the notes of the protection of the positions opened, the closings
    of the positions the exchange would not protect (R3.1.2), the attempts that failed before an order went through
    (ADR errori-temporanei-ritentati-in-ogni-passo-del-ciclo), the orders at limit left waiting on the exchange
    when the cycle ends (R1.5.6), and the closings that took only a part of their position (R5.4.1).
    """

    orders: tuple[Order, ...] = ()
    notes: tuple[ProtectionNote, ...] = ()
    unprotected: frozenset[ClientOrderId] = frozenset()
    failed_attempts: tuple[FailedOrderAttempt, ...] = ()
    waiting: tuple[WaitingOrder, ...] = ()
    partial: frozenset[ClientOrderId] = frozenset()

    @classmethod
    def joined(cls, outcomes: list[FlowOrdersOutcome]) -> FlowOrdersOutcome:
        return cls(
            orders=tuple(order for outcome in outcomes for order in outcome.orders),
            notes=tuple(note for outcome in outcomes for note in outcome.notes),
            unprotected=frozenset(order_id for outcome in outcomes for order_id in outcome.unprotected),
            waiting=tuple(order for outcome in outcomes for order in outcome.waiting),
            partial=frozenset(order_id for outcome in outcomes for order_id in outcome.partial),
        )


@dataclass(frozen=True, slots=True)
class FlowOrderProtection:
    """Who protects a position a flow opens, who cancels what is left of it when the flow closes it (R3.1.2), and who
    replaces it when the agent updates its exit plan (R3.1.3); on a shared asset, who sets what waits on the exchange
    for the quotas after every order (R1.1.10).
    """

    protect: ProtectFlowPositionUseCase
    cancel: CancelProtectionsUseCase
    update: UpdateFlowProtectionUseCase
    align: AlignQuotaProtectionsUseCase


@dataclass(frozen=True, slots=True)
class _Sending:
    exchange: ExchangeConnection
    access: TradingAccess
    command: ExecuteFlowOrdersCommand
    calls: RetriedCalls

    def source(self, order: FlowOrder) -> OrderSource:
        return OrderSource(OrderOrigin.FLOW, flow=FlowLink(self.command.flow_id, self.command.planned_at, order.asset))

    def request(self, order: FlowOrder, leverage: int, market_order: MarketOrder) -> OrderRequest:
        return OrderRequest(self.command.account_id, self.source(order), leverage, market_order)


@dataclass(frozen=True, slots=True)
class _AtLimit:
    """What an order of the agent puts on the book: the leverage of its position and, for an opening, the protection
    its executions get.
    """

    placement: LimitPlacement
    leverage: int
    protection: ProtectionRequest | None = None


class ExecuteFlowOrdersUseCase:
    """Sends the orders of a cycle on the account of the flow: the closings first, then the openings (R1.5.5).

    Each order is recorded once with the outcome the exchange gave it (R0.3.4): a refusal is an outcome and the next
    orders go on. A temporary error of the exchange is retried in the same cycle, for the reading, the leverage and the
    sending of the order alone, never for the orders already done; an order that failed is sent again with the same
    client order id only when the exchange does not know it (ADR errori-temporanei-ritentati-in-ogni-passo-del-ciclo).
    So are the access to the account and every placement, update and cancellation of a protection, each on its own
    (ADR protezioni-ritentate-nel-ciclo).
    An exchange that does not answer within the attempts stops the next orders and fails the cycle (R1.2.3).
    An executed opening gets its protection on the exchange, an executed closing leaves none behind (R3.1.2); an
    update replaces the protection of its position (R3.1.3). A closing of a part of the position takes that part,
    rounded to the step of the exchange, or the whole position when the rest would be worth less than the exchange
    minimum, and leaves the protections on what is left (R5.4.1, ADR chiusura-parziale-in-percentuale).
    For a flow that sends at limit an opening and a closing become an order waiting on the book, without protection
    until the exchange executes it and with the protections of the position left where they are; the updates do not
    change (R1.5.6, ADR ordine-a-limite-in-attesa-registrato-dalla-piattaforma). A closing of a part waits as a closing
    of a part, told by the same rule as at the market price (ADR chiusura-parziale-a-limite-seguita-per-la-sola-parte).
    On a shared asset a flow opens and closes its own quota: a closing takes the quota with an order that is not reduce
    only, an opening takes the lowest leverage of the flows of the asset, one flow at a time sends its order, a closed
    quota cancels the protections of its flow alone, and after every order those of the quotas are set again (R1.1.10,
    ADR aperture-e-chiusure-di-un-flusso-sulla-sua-quota).
    """

    def __init__(  # noqa: PLR0913, PLR0917 - the exchanges and the record of the orders, their protection and retry
        self,
        access: OpenTradingAccessUseCase,
        exchanges: Mapping[str, ExchangeConnection],
        orders: OrderRepositoryPort,
        slippage: Slippage,
        protection: FlowOrderProtection,
        retry: SendingRetryPort,
        waiting: PlaceWaitingOrderUseCase,
        shared: SharedAssets,
    ) -> None:
        self._access = access
        self._exchanges = exchanges
        self._orders = orders
        self._slippage = slippage
        self._protection = protection
        self._retry = retry
        self._waiting = waiting
        self._shared = shared

    def execute(self, command: ExecuteFlowOrdersCommand) -> FlowOrdersOutcome:
        if not command.orders:
            return FlowOrdersOutcome()
        calls = RetriedCalls(self._retry)
        access = calls.run(None, lambda: self._access.execute(OpenTradingAccessCommand(command.account_id)))
        sending = _Sending(supported_exchange(self._exchanges, access.exchange), access, command, calls)
        outcome = FlowOrdersOutcome.joined(
            [self._executed(sending, order) for order in in_sending_order(command.orders)]
        )
        return replace(outcome, failed_attempts=calls.failed)

    def _executed(self, sending: _Sending, order: FlowOrder) -> FlowOrdersOutcome:
        if isinstance(order, FlowUpdate):
            return self._updated(sending, order)
        with self._shared.held(sending.command.account_id, order.asset):
            outcome = self._closed(sending, order) if isinstance(order, FlowClosing) else self._opened(sending, order)
            if outcome.orders:
                self._aligned(sending, order.asset)
            return outcome

    def _aligned(self, sending: _Sending, asset: str) -> None:
        """The protections of a shared asset follow the quotas the order just moved."""
        command = AlignQuotaProtectionsCommand(sending.access, sending.command.account_id, asset, sending.calls)
        self._protection.align.execute(command)

    def _updated(self, sending: _Sending, update: FlowUpdate) -> FlowOrdersOutcome:
        """An update sends no order: it replaces the protections the position has waiting (R3.1.3)."""
        command = sending.command
        notes = self._protection.update.execute(
            UpdateFlowProtectionCommand(sending.access, command.account_id, command.flow_id, update, sending.calls)
        )
        return FlowOrdersOutcome(notes=notes)

    def _closed(self, sending: _Sending, closing: FlowClosing) -> FlowOrdersOutcome:
        holder = (sending.command.account_id, sending.command.flow_id)
        position = self._retried(
            sending,
            closing.asset,
            lambda: self._shared.position(sending.exchange.account, sending.access, holder, closing.asset),
        )
        if position is None:
            # Closed on the exchange meanwhile, by a liquidation or by hand: there is nothing left to close.
            operations.info("nessuna posizione da chiudere", extra={"coin": closing.asset})
            return FlowOrdersOutcome()
        size = self._closing_size(sending, closing, position)
        wait = sending.command.limit_wait_minutes
        if wait is not None:
            at_limit = _AtLimit(LimitPlacement.closing(position, size), position.leverage)
            return self._put_waiting(sending, closing, wait, at_limit)
        request = sending.request(closing, position.leverage, position.closing_order(self._slippage, size))
        market = self._retried(sending, closing.asset, lambda: sending.exchange.market.order_market(closing.asset))
        order = self._recorded(self._sent(sending, request, market))
        if position.takes_part(size):
            return FlowOrdersOutcome((order,), partial=frozenset({order.id}))
        if order.execution is not None:
            # A cancellation tried again finds gone what the lost attempt cancelled: the whole of it goes again.
            cancellation = CancelProtectionsCommand(sending.command.account_id, closing.asset)
            of_flow = sending.command.flow_id if position.quota else None
            self._retried(sending, closing.asset, lambda: self._protection.cancel.execute(cancellation, of_flow))
        return FlowOrdersOutcome((order,))

    def _closing_size(self, sending: _Sending, closing: FlowClosing, position: HeldPosition) -> Decimal:
        """The size of the position the closing takes: the market of the asset is read only for a part of it."""
        if closing.fraction >= 1:
            return position.size
        market = self._retried(sending, closing.asset, lambda: sending.exchange.market.market(closing.asset))
        return position.closing_size(closing.fraction, market)

    def _opened(self, sending: _Sending, opening: FlowOpening) -> FlowOrdersOutcome:
        account_id, flow_id = sending.command.account_id, sending.command.flow_id
        leverage = self._retried(
            sending,
            opening.asset,
            lambda: self._shared.leverage(account_id, flow_id, opening.asset, opening.leverage),
        )
        opening = replace(opening, leverage=leverage)
        wait = sending.command.limit_wait_minutes
        if wait is not None:
            placement = LimitPlacement.opening(opening.asset, opening.direction, opening.value)
            return self._put_waiting(sending, opening, wait, _AtLimit(placement, opening.leverage, opening.protection))
        market = self._retried(sending, opening.asset, lambda: sending.exchange.market.order_market(opening.asset))
        market.require_leverage(opening.leverage)
        market_order = MarketOrder.opening(
            opening.asset, opening.direction, market.size_for(opening.value), self._slippage
        )
        request = sending.request(opening, opening.leverage, market_order)
        refusal = self._retried(
            sending,
            opening.asset,
            lambda: leverage_refusal(sending.exchange.account, sending.access, market, opening.leverage),
        )
        if refusal is not None:
            return FlowOrdersOutcome((self._recorded(Order.rejected(request, refusal)),))
        order = self._recorded(self._sent(sending, request, market))
        if order.execution is None:
            return FlowOrdersOutcome((order,))
        return self._protected(sending, opening, order, (order.execution, market))

    def _put_waiting(
        self, sending: _Sending, order: FlowOpening | FlowClosing, wait_minutes: int, at_limit: _AtLimit
    ) -> FlowOrdersOutcome:
        """The order at limit left on the book, or the refusal of the exchange recorded as its outcome (R1.5.6)."""
        command = PlaceWaitingOrderCommand(
            sending.access,
            sending.command.account_id,
            sending.source(order),
            at_limit.leverage,
            at_limit.placement,
            wait_minutes,
            at_limit.protection,
            sending.calls,
            self._book_of(sending, at_limit.placement.coin),
            sending.command.limit_expires_at,
        )
        placed = self._waiting.execute(command)
        if isinstance(placed, Order):
            return FlowOrdersOutcome((placed,))
        return FlowOrdersOutcome(waiting=(placed,))

    def _book_of(self, sending: _Sending, asset: str) -> Callable[[], Market]:
        """The market of the asset with its order book, read from the exchange at every call."""
        return lambda: self._retried(sending, asset, lambda: sending.exchange.market.order_market(asset))

    def _sent(self, sending: _Sending, request: OrderRequest, market: Market) -> Order:
        attempt = OrderSending(sending.exchange.account, sending.access, request, market).attempt
        return self._retried(sending, request.market_order.coin, attempt)

    @staticmethod
    def _retried[T](sending: _Sending, asset: str, call: Callable[[], T]) -> T:
        return sending.calls.run(asset, call)

    def _recorded(self, order: Order) -> Order:
        self._orders.add(order)
        return order

    def _protected(
        self, sending: _Sending, opening: FlowOpening, order: Order, executed: tuple[Execution, Market]
    ) -> FlowOrdersOutcome:
        execution, market = executed
        command = ProtectFlowPositionCommand(
            sending.access,
            sending.command.account_id,
            sending.command.flow_id,
            sending.source(opening),
            opening,
            execution.average_price,
            market,
            sending.calls,
        )
        protection = self._protection.protect.execute(command)
        if protection.closing is None:
            return FlowOrdersOutcome((order,), protection.notes)
        closing = protection.closing
        return FlowOrdersOutcome((order, closing), protection.notes, frozenset({closing.id}))
