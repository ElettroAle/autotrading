from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal

from autotrading.domain.margin_mode import MarginMode
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.errors import (
    InsufficientMarginError,
    LimitOrderWouldCrossBookError,
    OrderBelowMinimumValueError,
    OrderSizeOffStepError,
    ReduceOnlyWithoutPositionError,
)
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.protection_order import ProtectionOrder
from autotrading.domain.orders.simulation.simulated_account import SimulatedAccount
from autotrading.domain.orders.simulation.simulated_fill import SimulatedFill, SimulatedTrade
from autotrading.domain.orders.simulation.simulated_limit_order import SimulatedLimitOrder
from autotrading.domain.orders.simulation.simulated_position import SimulatedPosition, reducible
from autotrading.domain.orders.slippage import Slippage

ZERO = Decimal(0)
ONE = Decimal(1)
# The margin a position must keep is half the one it holds at the largest leverage of the asset, as on Hyperliquid.
MAINTENANCE_SHARE = Decimal(2)


@dataclass(frozen=True, slots=True)
class _Split:
    """How much of an order closes the position held and how much opens one in its own direction."""

    closed: Decimal
    opened: Decimal

    @property
    def size(self) -> Decimal:
        return self.closed + self.opened


@dataclass(frozen=True, slots=True)
class _Terms:
    """What the market asks of an execution: the share of its value it takes as fee and the largest leverage of the
    asset, which the margin a position must keep comes from.
    """

    fee_rate: Decimal
    max_leverage: int


@dataclass(frozen=True, slots=True)
class _Execution:
    order: MarketOrder | LimitOrder
    split: _Split
    price: Decimal
    leverage: int
    terms: _Terms

    @property
    def size(self) -> Decimal:
        return self.split.size

    @property
    def fee(self) -> Decimal:
        return self.size * self.price * self.terms.fee_rate


@dataclass(frozen=True, slots=True)
class _Liquidation:
    price: Decimal
    realized: Decimal


class SimulatedExecution:
    """Executes orders on a virtual account with the rules of the real market (R6.3.2), the engine the replay reuses
    (R4.2.3).

    An order executes at the average price of the levels of the order book that fill it, when the market carries one
    (R6.3.3), else at the current price moved against it by the slippage of the simulation; never beyond the slippage
    the order accepts. It pays the fee of the market on its value. A position opens with the margin mode the account has
    set for its asset (R6.3.6).

    An order at limit waits at its price and executes whole, at that price, with the fee of who adds liquidity (R6.3.4,
    ADR ordini-a-limite-del-simulato-eseguiti-sugli-scambi-reali).
    """

    def __init__(self, slippage: Slippage) -> None:
        self._slippage = slippage

    def market_order(
        self, account: SimulatedAccount, market: Market, order: MarketOrder, leverage: int, at: datetime
    ) -> SimulatedTrade:
        """Raises the errors of the rules of the market, InsufficientMarginError and ReduceOnlyWithoutPositionError."""
        market.require_leverage(leverage)
        _require_on_step(market, order)
        _require_minimum_value(market, order, market.mid_price)
        trade, short_of_margin = self._market_trade(account, market, order, leverage, at)
        if short_of_margin:
            raise InsufficientMarginError(order.coin)
        return trade

    def executes(
        self, account: SimulatedAccount, market: Market, order: MarketOrder, leverage: int, at: datetime
    ) -> bool:
        """Whether market_order would execute the order, on step and within the leverage of the market already."""
        if order.reduce_only and not reducible(account.position_of(order.coin), order.direction):
            return False
        if _below_minimum_value(market, order, market.mid_price):
            return False
        _, short_of_margin = self._market_trade(account, market, order, leverage, at)
        return not short_of_margin

    def _market_trade(
        self, account: SimulatedAccount, market: Market, order: MarketOrder, leverage: int, at: datetime
    ) -> tuple[SimulatedTrade, bool]:
        """The trade the order makes and whether what it opens goes beyond the margin of the account."""
        held = account.position_of(order.coin)
        split = _split_of(order, held)
        terms = _Terms(market.taker_fee_rate, market.max_leverage)
        price = self._price(market, order, split.size)
        trade = _executed(account, held, _Execution(order, split, price, leverage, terms), at)
        return trade, bool(split.opened and trade.account.available_margin < 0)

    @staticmethod
    def limit_order(
        account: SimulatedAccount, market: Market, order: LimitOrder, leverage: int, at: datetime
    ) -> SimulatedLimitOrder:
        """The order as it waits from the instant on, accepted on the market read to price it.

        Raises the errors of the rules of the market, LimitOrderWouldCrossBookError for a price the book would execute
        at once, InsufficientMarginError and ReduceOnlyWithoutPositionError.
        """
        market.require_leverage(leverage)
        _require_on_step(market, order)
        _require_minimum_value(market, order, order.price)
        if order.reduce_only:
            _reduced(order, account.position_of(order.coin))
        _require_off_the_book(market, order)
        waiting = SimulatedLimitOrder(order, leverage, market.maker_fee_rate, market.max_leverage, at, at)
        if waiting.committed_margin > account.available_margin:
            raise InsufficientMarginError(order.coin)
        return waiting

    @staticmethod
    def limit_fill(account: SimulatedAccount, waiting: SimulatedLimitOrder, at: datetime) -> SimulatedTrade:
        """The whole order executed at its price by a real trade that went beyond it: the margin it committed while it
        waited becomes the margin of its position. The account is the one without the order.

        Raises ReduceOnlyWithoutPositionError for an order that only reduces a position no longer there.
        """
        order = waiting.order
        held = account.position_of(order.coin)
        terms = _Terms(waiting.fee_rate, waiting.max_leverage)
        execution = _Execution(order, _split_of(order, held), order.price, waiting.leverage, terms)
        return _executed(account, held, execution, at)

    def protection(
        self, account: SimulatedAccount, market: Market, protection: ProtectionOrder, at: datetime
    ) -> SimulatedTrade:
        """The position, or the quantity the protection of a quota names, closed at the market, the price of the
        protection being reached: always with the slippage of the simulation, whatever order book the market carries
        (R6.3.3, R1.1.10).
        """
        held = account.position_of(protection.asset)
        if held is None or held.direction is not protection.closing_direction:
            raise ReduceOnlyWithoutPositionError(protection.asset)
        size = held.size if protection.size is None else min(protection.size, held.size)
        closing = held.held.closing_order(self._slippage, size)
        return self.market_order(account, replace(market, depth=None), closing, held.leverage, at)

    @staticmethod
    def liquidation(account: SimulatedAccount, position: SimulatedPosition, at: datetime) -> SimulatedTrade:
        """An isolated position closed at its liquidation price: it loses at most its margin and pays no fee."""
        price = position.liquidation_price
        realized = max(position.unrealized_pnl(price), -position.margin)
        return _liquidated(account, position, _Liquidation(price, realized), at)

    @staticmethod
    def common_liquidation(account: SimulatedAccount, position: SimulatedPosition, at: datetime) -> SimulatedTrade:
        """A position in common closed at its last price, without fee, as the account is liquidated: the last one
        closed leaves the balance with nothing owed (ADR liquidazione-del-margine-in-comune-sul-simulato).
        """
        price = position.mark
        return _liquidated(account, position, _Liquidation(price, position.unrealized_pnl(price)), at)

    def _price(self, market: Market, order: MarketOrder, size: Decimal) -> Decimal:
        """The price of the size the order executes, never beyond the slippage the order accepts."""
        worst = order.slippage.against(market.mid_price, is_buy=order.is_buy)
        price = self._book_price(market, order, size)
        if price is None:
            price = self._slippage.against(market.mid_price, is_buy=order.is_buy)
        return min(price, worst) if order.is_buy else max(price, worst)

    def _book_price(self, market: Market, order: MarketOrder, size: Decimal) -> Decimal | None:
        """The price the order book gives the size, the part beyond its levels with the slippage of the simulation."""
        if market.depth is None:
            return None
        return market.depth.average_price(is_buy=order.is_buy, size=size, beyond=self._slippage)


def _liquidated(
    account: SimulatedAccount, position: SimulatedPosition, liquidation: _Liquidation, at: datetime
) -> SimulatedTrade:
    after = account.with_position(position.coin, None).moved(liquidation.realized)
    spared = after.uncovered_loss if position.in_common else ZERO
    fill = SimulatedFill(
        coin=position.coin,
        is_buy=position.direction is Direction.SHORT,
        size=position.size,
        price=liquidation.price,
        fee=ZERO,
        realized_pnl=liquidation.realized + spared,
        start_position=position.signed_size,
        liquidation=True,
        executed_at=at,
    )
    return SimulatedTrade(fill, after.moved(spared))


def _require_on_step(market: Market, order: MarketOrder | LimitOrder) -> None:
    if order.size <= 0 or order.size != order.size.quantize(market.size_step):
        raise OrderSizeOffStepError(order.coin, market.size_step)


def _require_minimum_value(market: Market, order: MarketOrder | LimitOrder, price: Decimal) -> None:
    """An order that only reduces a position is worth whatever is left of it."""
    if _below_minimum_value(market, order, price):
        raise OrderBelowMinimumValueError(order.coin, market.min_order_value)


def _below_minimum_value(market: Market, order: MarketOrder | LimitOrder, price: Decimal) -> bool:
    return not order.reduce_only and order.size * price < market.min_order_value


def _reduced(order: MarketOrder | LimitOrder, held: SimulatedPosition | None) -> SimulatedPosition:
    """The position an order that only reduces one has to reduce."""
    if reducible(held, order.direction):
        return held
    raise ReduceOnlyWithoutPositionError(order.coin)


def _require_off_the_book(market: Market, order: LimitOrder) -> None:
    """A buy at the best ask or above, or a sell at the best bid or below, would be executed at once."""
    if market.depth is None:
        return
    best_bid, best_ask = market.depth.best_price(is_buy=True), market.depth.best_price(is_buy=False)
    crosses_asks = order.is_buy and best_ask is not None and order.price >= best_ask
    crosses_bids = not order.is_buy and best_bid is not None and order.price <= best_bid
    if crosses_asks or crosses_bids:
        raise LimitOrderWouldCrossBookError(order.coin, best_bid, best_ask)


def _split_of(order: MarketOrder | LimitOrder, held: SimulatedPosition | None) -> _Split:
    if order.reduce_only:
        return _Split(min(order.size, _reduced(order, held).size), ZERO)
    if held is None or held.direction is order.direction:
        return _Split(ZERO, order.size)
    closed = min(order.size, held.size)
    return _Split(closed, order.size - closed)


def _executed(
    account: SimulatedAccount, held: SimulatedPosition | None, execution: _Execution, at: datetime
) -> SimulatedTrade:
    coin = execution.order.coin
    realized, remaining = _closing(held, execution)
    position = _opening(remaining, execution, account.margin_mode_of(coin), at)
    after = account.with_position(coin, position).moved(realized - execution.fee)
    spared = after.uncovered_loss if held is not None and held.in_common else ZERO
    fill = SimulatedFill(
        coin=coin,
        is_buy=execution.order.is_buy,
        size=execution.size,
        price=execution.price,
        fee=execution.fee,
        realized_pnl=realized + spared,
        start_position=ZERO if held is None else held.signed_size,
        liquidation=False,
        executed_at=at,
    )
    return SimulatedTrade(fill, after.moved(spared))


def _closing(held: SimulatedPosition | None, execution: _Execution) -> tuple[Decimal, SimulatedPosition | None]:
    """The PnL the order realizes on the position held, and what is left of it."""
    closed = execution.split.closed
    if held is None or not closed:
        return ZERO, held
    realized = (execution.price - held.entry_price) * (closed if held.direction is Direction.LONG else -closed)
    if closed == held.size:
        return realized, None
    left = held.size - closed
    return realized, _resized(held, left, held.margin * left / held.size, held.entry_price)


def _opening(
    held: SimulatedPosition | None, execution: _Execution, margin_mode: MarginMode, at: datetime
) -> SimulatedPosition | None:
    """The position after the part of the order that opens, added to the one held on the same side. A new position owes
    the funding of the hours after the instant it opens at (R6.3.5).
    """
    opened = execution.split.opened
    if not opened:
        return held
    margin = opened * execution.price / execution.leverage
    if held is None:
        maintenance = ONE / (MAINTENANCE_SHARE * execution.terms.max_leverage)
        order = execution.order
        return SimulatedPosition(
            order.coin,
            order.direction,
            opened,
            execution.leverage,
            execution.price,
            margin,
            maintenance,
            funded_until=at,
            margin_mode=margin_mode,
        )
    size = held.size + opened
    entry = (held.entry_price * held.size + execution.price * opened) / size
    return _resized(held, size, held.margin + margin, entry)


def _resized(held: SimulatedPosition, size: Decimal, margin: Decimal, entry: Decimal) -> SimulatedPosition:
    return SimulatedPosition(
        held.coin,
        held.direction,
        size,
        held.leverage,
        entry,
        margin,
        held.maintenance_rate,
        funded_until=held.funded_until,
        margin_mode=held.margin_mode,
    )
