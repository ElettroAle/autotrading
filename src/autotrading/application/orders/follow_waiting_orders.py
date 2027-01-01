import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from autotrading.application.orders.cancel_protections import CancelProtectionsCommand
from autotrading.application.orders.execute_flow_orders import (
    ExecuteFlowOrdersCommand,
    ExecuteFlowOrdersUseCase,
    FlowOrderProtection,
)
from autotrading.application.orders.follow_flow_orders import FollowFlowOrdersCommand, FollowFlowOrdersUseCase
from autotrading.application.orders.open_trading_access import OpenTradingAccessCommand, OpenTradingAccessUseCase
from autotrading.application.orders.ports import (
    ExchangeConnection,
    OrderClockPort,
    OrderFlowNamePort,
    OrderRepositoryPort,
    ProtectionRepositoryPort,
    SendingRetryPort,
    WaitingOrderRepositoryPort,
    WaitingOrdersExclusionPort,
)
from autotrading.application.orders.protect_flow_position import ProtectFlowPositionCommand, ProtectionOutcome
from autotrading.application.orders.sending import OrderSending, RetriedCalls, supported_exchange
from autotrading.application.orders.shared_assets import SharedAssets
from autotrading.domain.errors import AutotradingError
from autotrading.domain.orders.client_order_id import ClientOrderId
from autotrading.domain.orders.execution import Execution
from autotrading.domain.orders.execution_shares import ExecutionShares, executed_whole
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.limit_order import LimitOrderState
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.order import Order, OrderRequest, OrderStatus
from autotrading.domain.orders.protection_kind import ProtectionKind
from autotrading.domain.orders.slippage import Slippage
from autotrading.domain.orders.trading_access import TradingAccess
from autotrading.domain.orders.waiting_order import WaitingOrder

operations = logging.getLogger("autotrading.orders")

SECONDS_IN_A_MINUTE = 60


class WaitingEnd(StrEnum):
    """How a run leaves the orders it follows: concluded only once executed or expired, concluded now as at their
    expiry, or cancelled now with nothing sent for what is left of them.
    """

    WHEN_DUE = "a scadenza"
    AT_MARKET = "resto a mercato"
    CANCELLED = "annullato"


@dataclass(frozen=True, slots=True)
class FollowWaitingOrdersCommand:
    """The orders at limit to follow: those waiting on an account, on one of its assets alone, or those of a flow, and
    how the run leaves them.
    """

    account_id: UUID | None = None
    flow_id: UUID | None = None
    asset: str | None = None
    end: WaitingEnd = WaitingEnd.WHEN_DUE


@dataclass(frozen=True, slots=True)
class WaitingOrderRecords:
    """What the platform remembers of the orders it follows: those waiting, those recorded with their outcome, the
    protections of their positions and the names of their flows.
    """

    waiting: WaitingOrderRepositoryPort
    orders: OrderRepositoryPort
    protections: ProtectionRepositoryPort
    flow_names: OrderFlowNamePort


@dataclass(frozen=True, slots=True)
class WaitingOrderActions:
    """What a followed order sets going: the protection of its position, the opening that follows the closing of a
    reversal, and the notices and the history of what it left behind.
    """

    protection: FlowOrderProtection
    execute: ExecuteFlowOrdersUseCase
    follow: FollowFlowOrdersUseCase


@dataclass(frozen=True, slots=True)
class WaitingOrderGuards:
    """What keeps a run alone on its account, retries its temporary errors and tells it the time, and the quotas of
    the assets the flows share (R1.1.10).
    """

    exclusion: WaitingOrdersExclusionPort
    retry: SendingRetryPort
    clock: OrderClockPort
    shared: SharedAssets


class _OneAttempt:
    """Between the cycles nothing is called again: a temporary error leaves the order to the next check."""

    def run[T](self, call: Callable[[], T], failed: Callable[[int, AutotradingError], None]) -> T:
        try:
            return call()
        except AutotradingError as error:
            failed(1, error)
            raise


@dataclass(frozen=True, slots=True)
class _Run:
    """One run on the orders of an account: its exchange, its access, its calls and the instant it reads the waits.

    An order sent to the market is always sent until the exchange answers, and asked for by its identifier before it
    goes again: it is never sent twice.
    """

    exchange: ExchangeConnection
    access: TradingAccess
    calls: RetriedCalls
    sending: RetriedCalls
    end: WaitingEnd
    now: datetime
    shared: SharedAssets

    def state_of(self, order: WaitingOrder) -> LimitOrderState | None:
        account = self.exchange.account
        return self.calls.run(order.order.coin, lambda: account.limit_order_state(self.access, order.order))

    def executed(self, order: WaitingOrder) -> Execution | None:
        state = self.state_of(order)
        return None if state is None else state.execution

    def position(self, order: WaitingOrder) -> HeldPosition | None:
        """The position the order works on: that of its flow, its quota on a shared asset (R1.1.10)."""
        coin, holder = order.order.coin, (order.account_id, order.flow_id)
        return self.calls.run(coin, lambda: self.shared.position(self.exchange.account, self.access, holder, coin))

    def cancel(self, order: WaitingOrder) -> None:
        account = self.exchange.account
        self.calls.run(order.order.coin, lambda: account.cancel_limit_order(self.access, order.order))

    def ends(self, order: WaitingOrder, state: LimitOrderState | None) -> bool:
        """An order the book no longer holds waits no longer, whoever took it off."""
        return self.end is not WaitingEnd.WHEN_DUE or order.expired_at(self.now) or state is None or not state.resting

    def sends_rest(self, order: WaitingOrder) -> bool:
        """Only the end of the wait sends what is left to the market; an order cancelled before it sends nothing."""
        return self.end is WaitingEnd.AT_MARKET or (self.end is WaitingEnd.WHEN_DUE and order.expired_at(self.now))

    def minutes_left(self, order: WaitingOrder) -> int:
        return int((order.expires_at - self.now).total_seconds() // SECONDS_IN_A_MINUTE)


@dataclass(frozen=True, slots=True)
class _Rest:
    """What is left of an order sent to the market, and whether it takes the whole position it closes."""

    order: MarketOrder
    closes_position: bool = False


@dataclass(frozen=True, slots=True)
class _Parts:
    """What the exchange executed of a concluded order at its price, the order that sent the rest to the market and
    whether that rest took the whole position.
    """

    at_limit: Execution | None
    rest: Order | None = None
    rest_closes_position: bool = False

    @property
    def at_market(self) -> Execution | None:
        return None if self.rest is None else self.rest.execution

    @property
    def whole(self) -> Execution | None:
        return executed_whole(self.at_limit, self.at_market)

    @property
    def refused_rest(self) -> tuple[Order, ...]:
        return () if self.rest is None or self.rest.rejection is None else (self.rest,)

    def closes(self, order: WaitingOrder) -> bool:
        """The position is closed when the book took the whole closing of it, or the market the whole of what was left
        of it; a closing of a part leaves it open unless its rest took the whole position (ADR
        chiusura-parziale-a-limite-seguita-per-la-sola-parte).
        """
        at_market = self.rest is not None and self.rest.status is OrderStatus.FILLED and self.rest_closes_position
        return at_market or (not order.closes_part and order.left_after(self.at_limit) <= 0)


@dataclass(frozen=True, slots=True)
class _Told:
    """What a concluded order hands to who tells it: the orders, and the closing of a position left without stop."""

    orders: tuple[Order, ...] = ()
    unprotected: frozenset[ClientOrderId] = frozenset()


class FollowWaitingOrdersUseCase:
    """Follows the orders at limit the platform has waiting on the exchange until each is concluded (R1.5.6, ADR
    ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti).

    The first execution of an opening gets the protection of its plan, which covers the position as it grows. An order
    executed for the whole is recorded with the outcome read, forgotten among the waiting ones and told: the opening
    with its notice, the closing in the history, leaving no protection behind. Once its wait is over the order is
    cancelled, what it executed is read again and what is left goes to the market under a new identifier of the same
    flow: what is left of an opening worth less than the minimum of the exchange is not sent, what is left of a closing
    closes the whole position. A closing of a part never closes the position by itself and leaves its protections:
    only what is missing of the part goes to the market, the whole position when what it would leave is worth less
    than the minimum of the exchange, nothing when what is missing is (Bug 869, ADR
    chiusura-parziale-a-limite-seguita-per-la-sola-parte). A closing whose position is gone, by a stop loss, a take
    profit or a liquidation, is cancelled and concluded with nothing else: the reconciliation records that closing with
    its reason. The closing of
    a reversal is followed by its opening, at limit until the same instant when the book took the whole closing in
    time, at the market price otherwise.

    A run asked to conclude sends the rest to the market at once, one asked to cancel sends nothing. The account is
    held for the whole run with the exclusion of its reconciliations. Between the cycles nothing but the sending of an
    order to the market is called again: a temporary error leaves the order to the next check and an error on one
    order leaves the others going. A run asked to conclude or to cancel retries as the cycles do and fails at the
    first error left.
    """

    def __init__(  # noqa: PLR0913, PLR0917 - the exchanges and what an order followed reads, sets going and is kept by
        self,
        access: OpenTradingAccessUseCase,
        exchanges: Mapping[str, ExchangeConnection],
        slippage: Slippage,
        records: WaitingOrderRecords,
        actions: WaitingOrderActions,
        guards: WaitingOrderGuards,
    ) -> None:
        self._access = access
        self._exchanges = exchanges
        self._slippage = slippage
        self._records = records
        self._actions = actions
        self._guards = guards

    def execute(self, command: FollowWaitingOrdersCommand) -> int:
        """The orders found waiting; none leaves the exchange and the account alone."""
        waiting = self._waiting(command)
        for account_id in dict.fromkeys(order.account_id for order in waiting):
            with self._guards.exclusion.hold(account_id):
                self._follow_account(account_id, command)
        return len(waiting)

    def _waiting(self, command: FollowWaitingOrdersCommand) -> tuple[WaitingOrder, ...]:
        if command.flow_id is not None:
            orders = self._records.waiting.waiting_of_flow(command.flow_id)
        elif command.account_id is not None:
            orders = self._records.waiting.of_account(command.account_id)
        else:
            orders = ()
        return tuple(order for order in orders if command.asset is None or order.order.coin == command.asset)

    def _follow_account(self, account_id: UUID, command: FollowWaitingOrdersCommand) -> None:
        # Read again once the account is held: another run may have concluded them meanwhile.
        orders = tuple(order for order in self._waiting(command) if order.account_id == account_id)
        if not orders:
            return
        sending = RetriedCalls(self._guards.retry)
        calls = RetriedCalls(_OneAttempt()) if command.end is WaitingEnd.WHEN_DUE else sending
        for order in orders:
            self._follow_apart(account_id, (calls, sending), command.end, order)

    def _follow_apart(
        self, account_id: UUID, calls: tuple[RetriedCalls, RetriedCalls], end: WaitingEnd, order: WaitingOrder
    ) -> None:
        if end is not WaitingEnd.WHEN_DUE:
            self._follow(self._run(account_id, calls, end), order)
            return
        try:
            self._follow(self._run(account_id, calls, end), order)
        except AutotradingError as error:
            operations.warning(
                "ordine in attesa lasciato al controllo successivo",
                extra={"order_id": str(order.id.value), "coin": order.order.coin, "error": str(error)},
            )

    def _run(self, account_id: UUID, calls: tuple[RetriedCalls, RetriedCalls], end: WaitingEnd) -> _Run:
        reading, sending = calls
        access = reading.run(None, lambda: self._access.execute(OpenTradingAccessCommand(account_id)))
        exchange = supported_exchange(self._exchanges, access.exchange)
        return _Run(exchange, access, reading, sending, end, self._guards.clock.now(), self._guards.shared)

    def _follow(self, run: _Run, order: WaitingOrder) -> None:
        state = run.state_of(order)
        execution = None if state is None else state.execution
        if order.left_after(execution) <= 0:
            self._conclude(run, order, _Parts(execution))
        elif not order.is_opening and run.position(order) is None:
            self._end(replace(run, end=WaitingEnd.CANCELLED), order, told=False)
        elif run.ends(order, state):
            self._end(run, order)
        else:
            self._progress(run, order, execution)

    def _progress(self, run: _Run, order: WaitingOrder, execution: Execution | None) -> None:
        """An order still waiting: the position its new executions opened is protected before they are remembered."""
        if execution is None or not order.has_new_executions(execution):
            return
        protection = self._protection_of(run, order, execution)
        if protection is not None and not self._has_stop(order):
            # The exchange refused the stop loss and the position was closed: nothing more of the order may open it.
            self._end(replace(run, end=WaitingEnd.CANCELLED), order, protection=protection)
            return
        self._records.waiting.record_filled(order.id, execution.filled_size)

    def _end(
        self, run: _Run, order: WaitingOrder, *, told: bool = True, protection: ProtectionOutcome | None = None
    ) -> None:
        """The order taken off the book, what it executed read again, and what is left sent to the market when the run
        sends it.
        """
        run.cancel(order)
        at_limit = run.executed(order)
        parts = _Parts(at_limit)
        if run.sends_rest(order) and order.left_after(at_limit) > 0:
            with self._guards.shared.held(order.account_id, order.order.coin):
                parts = self._rest_at_market(run, order, at_limit)
        self._conclude(run, order, parts, told=told, protection=protection)

    def _rest_at_market(self, run: _Run, order: WaitingOrder, at_limit: Execution | None) -> _Parts:
        coin = order.order.coin
        market = run.calls.run(coin, lambda: run.exchange.market.order_market(coin))
        rest = (
            self._opening_rest(order, at_limit, market)
            if order.is_opening
            else self._closing_rest(run, order, at_limit, market)
        )
        if rest is None:
            return _Parts(at_limit)
        request = OrderRequest(order.account_id, order.source, order.leverage, rest.order)
        sent = run.sending.run(coin, OrderSending(run.exchange.account, run.access, request, market).attempt)
        self._records.orders.add(sent)
        return _Parts(at_limit, sent, rest.closes_position)

    def _opening_rest(self, order: WaitingOrder, at_limit: Execution | None, market: Market) -> _Rest | None:
        """What is left of an opening, unless the exchange would refuse so little."""
        limit, left = order.order, order.left_after(at_limit)
        if market.below_minimum(left):
            return None
        return _Rest(MarketOrder.opening(limit.coin, limit.direction, left, self._slippage))

    def _closing_rest(self, run: _Run, order: WaitingOrder, at_limit: Execution | None, market: Market) -> _Rest | None:
        """The whole position left by a closing of the position, whatever it is worth; what is missing of a closing of
        a part, by the rule of the part (ADR chiusura-parziale-a-limite-seguita-per-la-sola-parte).
        """
        position = run.position(order)
        if position is None:
            return None
        if not order.closes_part:
            return _Rest(position.closing_order(self._slippage), closes_position=True)
        size = position.rest_of_part(order.left_after(at_limit), market)
        if size is None:
            return None
        return _Rest(position.closing_order(self._slippage, size), closes_position=not position.takes_part(size))

    def _conclude(
        self,
        run: _Run,
        order: WaitingOrder,
        parts: _Parts,
        *,
        told: bool = True,
        protection: ProtectionOutcome | None = None,
    ) -> None:
        self._records.orders.add(order.concluded(self._slippage, parts.at_limit))
        self._records.waiting.remove(order.id)
        if order.is_opening:
            self._tell(order, parts, self._opened(run, order, parts, protection))
            return
        closed = parts.closes(order)
        if told:
            self._tell(order, parts, self._closed(run, order, parts, closed=closed))
        if closed and told and run.end is not WaitingEnd.CANCELLED:
            self._open_following(run, order, in_time=parts.rest is None and run.end is WaitingEnd.WHEN_DUE)

    def _opened(self, run: _Run, order: WaitingOrder, parts: _Parts, protection: ProtectionOutcome | None) -> _Told:
        executed = parts.whole
        if executed is None:
            return _Told(parts.refused_rest)
        opened = Order.executed(order.request(self._slippage), executed)
        protection = protection or self._protection_of(run, order, executed)
        if protection is None or protection.closing is None:
            return _Told((opened, *parts.refused_rest))
        closing = protection.closing
        return _Told((opened, *parts.refused_rest, closing), frozenset({closing.id}))

    def _closed(self, run: _Run, order: WaitingOrder, parts: _Parts, *, closed: bool) -> _Told:
        """A closing is told once its position is closed for the whole, and then leaves no protection behind."""
        executed = parts.whole
        if not closed or executed is None:
            return _Told(parts.refused_rest)
        of_flow = order.flow_id if order.order.quota_entry_price is not None else None
        cancellation = CancelProtectionsCommand(order.account_id, order.order.coin, of_flow)
        run.calls.run(order.order.coin, lambda: self._actions.protection.cancel.execute(cancellation))
        return _Told((Order.executed(order.request(self._slippage), executed),))

    def _protection_of(self, run: _Run, order: WaitingOrder, executed: Execution) -> ProtectionOutcome | None:
        """The protection of the plan placed for the position the order opened, unless it has its stop loss already:
        the protection covers the whole position on the exchange, whatever the order adds to it.
        """
        opening, flow_id = order.protected_opening, order.flow_id
        if opening is None or flow_id is None or self._has_stop(order):
            return None
        coin = order.order.coin
        market = run.calls.run(coin, lambda: run.exchange.market.market(coin))
        command = ProtectFlowPositionCommand(
            run.access, order.account_id, flow_id, order.source, opening, executed.average_price, market, run.calls
        )
        with run.shared.held(order.account_id, coin):
            return self._actions.protection.protect.execute(command)

    def _has_stop(self, order: WaitingOrder) -> bool:
        placed = self._records.protections.placed(order.account_id, order.order.coin)
        return any(
            protection.kind is ProtectionKind.STOP_LOSS and protection.flow_id == order.flow_id for protection in placed
        )

    def _open_following(self, run: _Run, order: WaitingOrder, *, in_time: bool) -> None:
        """The opening of a reversal, once its closing closed the position: at limit until the instant the wait of the
        closing ends when the book took the whole closing in time, at the market price otherwise.
        """
        opening, link = order.following, order.source.flow
        if opening is None or link is None:
            return
        at_limit = in_time and not order.expired_at(run.now)
        command = ExecuteFlowOrdersCommand(
            order.account_id,
            link.flow_id,
            link.cycle_planned_at,
            (opening,),
            run.minutes_left(order) if at_limit else None,
            order.expires_at if at_limit else None,
        )
        sent = self._actions.execute.execute(command)
        self._follow_orders(order, _Told(sent.orders, sent.unprotected), {})

    def _tell(self, order: WaitingOrder, parts: _Parts, told: _Told) -> None:
        shares = ExecutionShares.of(parts.at_limit, parts.at_market)
        self._follow_orders(order, told, {} if shares is None else {order.id: shares})

    def _follow_orders(self, order: WaitingOrder, told: _Told, shares: Mapping[ClientOrderId, ExecutionShares]) -> None:
        link = order.source.flow
        if link is None or not told.orders:
            return
        flow_name = self._records.flow_names.flow_name(link.flow_id)
        if flow_name is None:
            return
        reversals = frozenset({order.order.coin}) if order.following is not None else frozenset()
        self._actions.follow.execute(
            FollowFlowOrdersCommand(
                link.flow_id, flow_name, link.cycle_planned_at, told.orders, told.unprotected, reversals, shares
            )
        )
