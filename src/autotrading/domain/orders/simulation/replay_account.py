"""The account of a trial on the past, on the engine of the simulated exchange (R4.2.3, ADR
candele-orarie-e-funding-scaricati-una-volta-per-la-prova).

Inside a candle the liquidation and the stop loss come first, then the take profit; a level the candle opens beyond
executes at the open. Margin is isolated.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum

from autotrading.domain.errors import AutotradingError
from autotrading.domain.orders.client_order_id import ClientOrderId
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.funding_rate import HourlyFundingRate
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.market_depth import DepthLevel, MarketDepth
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.protection_kind import ProtectionKind
from autotrading.domain.orders.protection_order import ProtectionOrder
from autotrading.domain.orders.protection_request import ProtectionRequest
from autotrading.domain.orders.simulation.simulated_account import SimulatedAccount
from autotrading.domain.orders.simulation.simulated_book import SimulatedBook, SimulatedProtection
from autotrading.domain.orders.simulation.simulated_execution import SimulatedExecution
from autotrading.domain.orders.simulation.simulated_fill import SimulatedFill
from autotrading.domain.orders.simulation.simulated_position import SimulatedPosition
from autotrading.domain.orders.slippage import Slippage
from autotrading.domain.orders.traded_range import TradedRange, TradedSpan

ZERO = Decimal(0)
# Half the spread of the book a past market is given: at least a step of a price of five significant figures.
HALF_SPREAD = Decimal("0.0001")


def with_past_book(market: Market) -> Market:
    """No order book of the past exists: an order at limit waits just off the price of the instant, on its own side."""
    bid, ask = (market.rounded_price(market.mid_price * (1 + side * HALF_SPREAD)) for side in (-1, 1))
    depth = MarketDepth((DepthLevel(bid, Decimal(1)),), (DepthLevel(ask, Decimal(1)),))
    return replace(market, depth=depth)


class ReplayCause(StrEnum):
    ORDER = "ordine"
    STOP_LOSS = "stop loss"
    TAKE_PROFIT = "take profit"
    LIQUIDATION = "liquidazione"


@dataclass(frozen=True, slots=True)
class CandlePrices:
    opened_at: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal


@dataclass(frozen=True, slots=True)
class ReplayPosition:
    """What the account remembers of an open position for its history."""

    coin: str
    direction: Direction
    leverage: int
    entry_price: Decimal
    opened_at: datetime
    margin: Decimal
    fees: Decimal
    realized_pnl: Decimal = ZERO


@dataclass(frozen=True, slots=True)
class ReplayClosing:
    """A position closed for the whole, with the cause and the tag the closing order carried."""

    position: ReplayPosition
    exit_price: Decimal
    closed_at: datetime
    cause: ReplayCause
    tag: str | None = None


@dataclass(frozen=True, slots=True)
class ReplayFill:
    size: Decimal
    price: Decimal
    fee: Decimal


@dataclass(frozen=True, slots=True)
class _Waiting:
    order: LimitOrder
    expires_at: datetime
    protection: ProtectionRequest | None
    tag: str | None


class ReplayAccount:
    """The virtual account of one trial: orders, protections, orders at limit, funding and its history, all in it."""

    def __init__(self, balance: Decimal, slippage: Slippage) -> None:
        self._engine = SimulatedExecution(slippage)
        self._slippage = slippage
        self._book = SimulatedBook(SimulatedAccount(balance))
        self._initial = balance
        self._positions: dict[str, ReplayPosition] = {}
        self._closed: list[ReplayClosing] = []
        self._waiting: dict[ClientOrderId, _Waiting] = {}
        self.fees = ZERO
        self.funding = ZERO

    @property
    def account(self) -> SimulatedAccount:
        return self._book.account

    @property
    def realized_pnl(self) -> Decimal:
        return self._book.account.balance - self._initial + self.fees - self.funding

    @property
    def closings(self) -> tuple[ReplayClosing, ...]:
        return tuple(self._closed)

    def position(self, coin: str) -> ReplayPosition | None:
        return self._positions.get(coin)

    def protection_levels(self, coin: str) -> tuple[Decimal | None, Decimal | None]:
        """The stop loss and the take profit waiting for the position of the coin."""
        levels = {p.kind: p.trigger_price for p in self._book.active(coin)}
        return levels.get(ProtectionKind.STOP_LOSS), levels.get(ProtectionKind.TAKE_PROFIT)

    def expire(self, market: Market, at: datetime) -> None:
        """The orders at limit of the asset whose wait ended by the instant go to the market at its price (R1.5.6)."""
        for waiting in self._waiting_on(market.coin):
            if at >= waiting.expires_at:
                self._expire(market, waiting, at)

    def open(  # noqa: PLR0913, PLR0917 - what an approved opening says
        self,
        market: Market,
        direction: Direction,
        value: Decimal,
        leverage: int,
        protection: ProtectionRequest,
        at: datetime,
    ) -> ReplayFill:
        """A market order worth the value at the price of the market, protected on its real entry price. Raises the
        errors of the rules of the market.
        """
        market.require_leverage(leverage)
        self._book = self._book.with_leverage(market.coin, leverage)
        order = MarketOrder.opening(market.coin, direction, market.size_for(value), self._slippage)
        self._book, fill = self._book.executed(self._engine, market, order, at)
        self._record(fill, ReplayCause.ORDER, None)
        self.protect(market, direction, protection)
        return ReplayFill(fill.size, fill.price, fill.fee)

    def part_of(self, market: Market, fraction: Decimal) -> Decimal | None:
        """The size a close of the fraction takes of the position of the coin; None for the whole of it (R5.4.1)."""
        held = self.account.position_of(market.coin)
        if held is None or fraction >= 1:
            return None
        return held.held.closing_size(fraction, market)

    def close(self, market: Market, fraction: Decimal, at: datetime, tag: str | None = None) -> ReplayFill | None:
        """The position, or the part of it, closed at the market; None when there is none."""
        held = self.account.position_of(market.coin)
        if held is None:
            return None
        order = held.held.closing_order(self._slippage, self.part_of(market, fraction) or held.size)
        self._book, fill = self._book.executed(self._engine, market, order, at)
        self._record(fill, ReplayCause.ORDER, tag)
        return ReplayFill(fill.size, fill.price, fill.fee)

    def protect(self, market: Market, direction: Direction, protection: ProtectionRequest) -> None:
        """The stop loss and the take profit of the position of the coin, in the place of those waiting (R3.1.2)."""
        coin = market.coin
        held = self.account.position_of(coin)
        if held is None:
            return
        levels = protection.levels_at(direction, held.entry_price)
        self._unprotect(coin)
        for kind, level in ((ProtectionKind.STOP_LOSS, levels.stop), (ProtectionKind.TAKE_PROFIT, levels.take_profit)):
            if level is not None:
                self._place(coin, kind, held.direction, market.rounded_price(level))

    def move_stop(self, market: Market, stop: Decimal) -> None:
        held = self.account.position_of(market.coin)
        if held is None:
            return
        for waiting in tuple(self._book.protections):
            if waiting.order.asset == market.coin and waiting.order.kind is ProtectionKind.STOP_LOSS:
                self._book = self._book.without_protection(waiting.order_id)
        self._place(market.coin, ProtectionKind.STOP_LOSS, held.direction, market.rounded_price(stop))

    def wait_at_limit(  # noqa: PLR0913, PLR0917 - the order at limit with what follows its execution
        self,
        market: Market,
        order: LimitOrder,
        leverage: int,
        at: datetime,
        wait: timedelta,
        protection: ProtectionRequest | None = None,
        tag: str | None = None,
    ) -> None:
        """The order left on the book at its price until the wait ends (R1.5.6)."""
        market.require_leverage(leverage)
        self._book = self._book.with_leverage(market.coin, leverage)
        self._book = self._book.with_limit_order(self._engine, market, order, at)
        self._waiting[order.id] = _Waiting(order, at + wait, protection, tag)

    def settle(self, market: Market, candle: CandlePrices, span: timedelta) -> None:
        """One candle of the asset of the market: orders at limit, then liquidation and stop loss, then take profit,
        then the position marked at the close.
        """
        filled_inside = self._settle_waiting(market, candle, span)
        held = self.account.position_of(market.coin)
        if held is None:
            return
        closed_at = candle.opened_at + span
        adverse = self._adverse_price(held, candle)
        # A position opened at limit inside the candle did not see its open, nor surely its favourable extreme.
        prices = (
            (adverse, candle.close)
            if filled_inside
            else (candle.open, adverse, self._favourable_price(held, candle), candle.close)
        )
        for price in prices:
            self._settle_at(market, price, closed_at)

    def pay_funding(self, market: Market, rates: Sequence[HourlyFundingRate]) -> None:
        """The funding of the hours due on the position of the coin, on its value at the price of the market."""
        settled = self._book.funded({market.coin: rates}, {market.coin: market})
        self._book = settled.book
        self.funding += sum((payment.amount for payment in settled.payments), ZERO)

    def _adverse_price(self, held: SimulatedPosition, candle: CandlePrices) -> Decimal:
        long = held.direction is Direction.LONG
        extreme = candle.low if long else candle.high
        stop, _ = self.protection_levels(held.coin)
        if stop is None or (extreme > stop if long else extreme < stop):
            return extreme
        return stop

    def _favourable_price(self, held: SimulatedPosition, candle: CandlePrices) -> Decimal:
        long = held.direction is Direction.LONG
        extreme = candle.high if long else candle.low
        _, target = self.protection_levels(held.coin)
        if target is None or (extreme < target if long else extreme > target):
            return extreme
        return target

    def _settle_at(self, market: Market, price: Decimal, at: datetime) -> None:
        if self.account.position_of(market.coin) is None:
            return
        settlement = self._book.settled(self._engine, {market.coin: replace(market, mid_price=price)}, at)
        before = self._book
        self._book = settlement.book
        for settled in settlement.fills:
            self._record(settled.fill, _cause_of(before, settled.fill, settled.client_order_id), None)

    def _waiting_on(self, coin: str) -> tuple[_Waiting, ...]:
        """The orders at limit of the asset still on the book: one with nothing left to reduce cancelled itself."""
        on_book = {order.id for order in self._book.orders}
        self._waiting = {order_id: waiting for order_id, waiting in self._waiting.items() if order_id in on_book}
        return tuple(waiting for waiting in self._waiting.values() if waiting.order.coin == coin)

    def _settle_waiting(self, market: Market, candle: CandlePrices, span: timedelta) -> bool:
        """The orders at limit of the asset on the candle; whether one executed inside it."""
        for waiting in self._waiting_on(market.coin):
            if candle.opened_at >= waiting.expires_at:
                self._expire(replace(market, mid_price=candle.open), waiting, candle.opened_at)
        if not self._waiting_on(market.coin):
            return False
        ended = candle.opened_at + span
        traded = TradedRange((TradedSpan(candle.opened_at, candle.low, candle.high),), ended)
        settlement = self._book.traded(self._engine, {market.coin: traded}, ended)
        self._book = settlement.book
        for settled in settlement.fills:
            if settled.client_order_id is None:
                continue
            waiting = self._waiting.pop(settled.client_order_id)
            self._record(settled.fill, ReplayCause.ORDER, waiting.tag)
            self._protect_waiting(market, waiting)
        return bool(settlement.fills)

    def _expire(self, market: Market, waiting: _Waiting, at: datetime) -> None:
        """At the end of the wait the order is cancelled and what it asked goes to the market (R1.5.6)."""
        del self._waiting[waiting.order.id]
        self._book = self._book.without_limit_order(waiting.order.id)
        order = waiting.order
        if order.reduce_only and self.account.position_of(market.coin) is None:
            return
        market_order = MarketOrder(
            order.coin, order.direction, order.size, self._slippage, reduce_only=order.reduce_only
        )
        try:
            self._book, fill = self._book.executed(self._engine, market, market_order, at)
        except AutotradingError:
            # The price left the order no room, below the minimum or beyond the margin: nothing executes.
            return
        self._record(fill, ReplayCause.ORDER, waiting.tag)
        self._protect_waiting(market, waiting)

    def _protect_waiting(self, market: Market, waiting: _Waiting) -> None:
        if waiting.protection is not None:
            self.protect(market, waiting.order.direction, waiting.protection)

    def _place(self, coin: str, kind: ProtectionKind, direction: Direction, price: Decimal) -> None:
        order = ProtectionOrder(coin, kind, direction, price)
        self._book = self._book.with_protection(SimulatedProtection(str(order.client_order_id.value), order))

    def _unprotect(self, coin: str) -> None:
        for waiting in tuple(self._book.protections):
            if waiting.order.asset == coin:
                self._book = self._book.without_protection(waiting.order_id)

    def _record(self, fill: SimulatedFill, cause: ReplayCause, tag: str | None) -> None:
        """The history of the positions: one entry from the first fill that opens to the one that closes it whole."""
        self.fees += fill.fee
        held = self._positions.get(fill.coin)
        left = self.account.position_of(fill.coin)
        if held is None:
            if left is not None:
                self._positions[fill.coin] = _opened(left, fill)
            return
        held = replace(held, fees=held.fees + fill.fee, realized_pnl=held.realized_pnl + fill.realized_pnl)
        if left is not None and left.direction is held.direction:
            self._positions[fill.coin] = replace(
                held, entry_price=left.entry_price, margin=max(held.margin, left.margin)
            )
            return
        del self._positions[fill.coin]
        self._closed.append(ReplayClosing(held, fill.price, fill.executed_at, cause, tag))
        if left is None:
            self._unprotect(fill.coin)
            return
        self._positions[fill.coin] = _opened(left, fill)


def _opened(position: SimulatedPosition, fill: SimulatedFill) -> ReplayPosition:
    return ReplayPosition(
        position.coin,
        position.direction,
        position.leverage,
        position.entry_price,
        fill.executed_at,
        position.margin,
        fill.fee,
    )


def _cause_of(before: SimulatedBook, fill: SimulatedFill, client_order_id: object) -> ReplayCause:
    if fill.liquidation:
        return ReplayCause.LIQUIDATION
    kind = next(p.order.kind for p in before.protections if p.order.client_order_id == client_order_id)
    return ReplayCause.STOP_LOSS if kind is ProtectionKind.STOP_LOSS else ReplayCause.TAKE_PROFIT
