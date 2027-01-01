from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal

from autotrading.application.orders.errors import (
    ExchangeRejectedOrderError,
    OrderExchangeUnavailableError,
    OrderNotAcknowledgedError,
)
from autotrading.domain.margin_mode import MarginMode
from autotrading.domain.orders.client_order_id import ClientOrderId
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.execution import Execution
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.limit_order import LimitOrder, LimitOrderState
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.market_depth import MarketDepth
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.trading_access import TradingAccess

EXECUTED_AT = datetime(2026, 11, 10, 12, 0, 1, 250000, tzinfo=UTC)
FEE_RATE = Decimal("0.00045")
# The executed price is never the mid price the size was computed on: the outcome is read, not expected.
PRICE_IMPACT = Decimal("1.0003")
NO_MATCH = "Order could not immediately match against any resting orders. asset=0"
UNKNOWN_ASSET = "Unknown asset"
REALIZED_ON_CLOSE = Decimal("1.75")
# What the exchange asks of an order that adds liquidity, in all: less than a market order pays.
LIMIT_FEE = Decimal("0.03")


def default_markets() -> dict[str, Market]:
    return {
        "BTC": Market("BTC", max_leverage=40, size_decimals=5, mid_price=Decimal(100000), min_order_value=Decimal(10)),
        "ETH": Market("ETH", max_leverage=25, size_decimals=4, mid_price=Decimal(4000), min_order_value=Decimal(10)),
    }


class FakeOrderExchangeAdapter:
    """An exchange of orders: markets, leverage and positions of each account, and what each order executed."""

    def __init__(self) -> None:
        self.markets = default_markets()
        self.leverages: dict[tuple[str, str], int] = {}
        self.margins: dict[tuple[str, str], MarginMode] = {}
        self.positions: dict[tuple[str, str], HeldPosition] = {}
        self.sent: list[MarketOrder] = []
        self.signers: list[TradingAccess] = []
        self.market_readings: list[str] = []
        # The order book of each asset, read only with the market of an order, and the assets it was read for.
        self.depths: dict[str, MarketDepth] = {}
        self.order_market_readings: list[str] = []
        # The books an asset shows after each reading of its market for an order, the first after the first.
        self.moved_depths: dict[str, list[MarketDepth]] = {}
        # The market each order was sent with, as the use case read it before.
        self.priced_on: list[Market] = []
        self.lookups: list[ClientOrderId] = []
        self.executions: dict[ClientOrderId, Execution] = {}
        self.price_moves: dict[str, Decimal] = {}
        self.rejection: str | None = None
        # Refuses only the orders that close: the opening executes, the closing does not.
        self.closing_rejection: str | None = None
        # Refuses the closing of the position on one asset only, with its message.
        self.closing_rejections: dict[str, str] = {}
        self.fill_ratio = Decimal(1)
        self.silent = False
        self.executes_when_silent = False
        self.reachable = True
        self.leverage_rejection: str | None = None
        # The price and the fee of every execution, when a scenario fixes them.
        self.fill_at: tuple[Decimal, Decimal] | None = None
        # The exchange stops answering once this many orders are executed.
        self.unreachable_after_orders: int | None = None
        # The next readings of a position or a market that fail, the next sendings that never reach the exchange,
        # and the next ones it executes but whose answer is lost.
        self.unreached_readings = 0
        self.unreached_sendings = 0
        self.lost_answers = 0
        # The PnL every closing realizes, when a scenario fixes it; None realizes what the price moved since opening.
        self.realized_on_close: Decimal | None = REALIZED_ON_CLOSE
        # How far an execution at the market price goes from the mid price.
        self.price_impact = PRICE_IMPACT
        # The orders at limit every sending asked to put on the book, those still on it, and those taken off it.
        self.limit_sent: list[LimitOrder] = []
        # The market each order at limit was put on the book with, as the use case read it to price the order.
        self.limit_priced_on: list[Market] = []
        self.resting: dict[ClientOrderId, LimitOrder] = {}
        self.limit_cancelled: list[ClientOrderId] = []
        # The refusals of the next orders at limit, the first for the first, each with its message.
        self.limit_rejections: list[str] = []
        # Who hears every execution, as the account of the address shows it after the order.
        self.observers: list[Callable[[TradingAccess, MarketOrder, Execution], None]] = []

    def hold(self, access: TradingAccess, position: HeldPosition) -> None:
        self.positions[access.value("account_address"), position.coin] = position

    def position(self, access: TradingAccess, coin: str) -> HeldPosition | None:
        self.signers.append(access)
        self._require_reachable()
        self._fail_reading()
        return self.positions.get((access.value("account_address"), coin))

    def market(self, coin: str) -> Market:
        self.market_readings.append(coin)
        self._require_reachable()
        self._fail_reading()
        market = self.markets.get(coin)
        if market is None:
            raise ExchangeRejectedOrderError(UNKNOWN_ASSET)
        return market

    def order_market(self, coin: str) -> Market:
        self.order_market_readings.append(coin)
        market = replace(self.market(coin), depth=self.depths.get(coin))
        if self.moved_depths.get(coin):
            self.depths[coin] = self.moved_depths[coin].pop(0)
        return market

    def set_leverage(self, access: TradingAccess, coin: str, leverage: int, margin: MarginMode) -> None:
        self._require_reachable()
        if self.leverage_rejection is not None:
            raise ExchangeRejectedOrderError(self.leverage_rejection)
        self.leverages[access.value("account_address"), coin] = leverage
        self.margins[access.value("account_address"), coin] = margin

    def place_market_order(self, access: TradingAccess, order: MarketOrder, market: Market) -> Execution:
        self.sent.append(order)
        self.priced_on.append(market)
        self._require_reachable()
        if self.unreached_sendings > 0:
            self.unreached_sendings -= 1
            raise OrderExchangeUnavailableError
        if self.lost_answers > 0:
            self.lost_answers -= 1
            self._execute(access, order)
            raise OrderExchangeUnavailableError
        if self.rejection is not None:
            raise ExchangeRejectedOrderError(self.rejection)
        if order.reduce_only and self.closing_rejection is not None:
            raise ExchangeRejectedOrderError(self.closing_rejection)
        if order.reduce_only and order.coin in self.closing_rejections:
            raise ExchangeRejectedOrderError(self.closing_rejections[order.coin])
        if self.price_moves.get(order.coin, Decimal(0)) > order.slippage.fraction:
            raise ExchangeRejectedOrderError(NO_MATCH)
        if self.silent:
            if self.executes_when_silent:
                self._execute(access, order)
            raise OrderNotAcknowledgedError
        return self._execute(access, order)

    def find_order(self, access: TradingAccess, order: MarketOrder) -> Execution | None:
        self.signers.append(access)
        self.lookups.append(order.id)
        return self.executions.get(order.id)

    def place_limit_order(self, access: TradingAccess, order: LimitOrder, market: Market) -> None:
        self.signers.append(access)
        self.limit_sent.append(order)
        self.limit_priced_on.append(market)
        self._require_reachable()
        if self.unreached_sendings > 0:
            self.unreached_sendings -= 1
            raise OrderExchangeUnavailableError
        if self.lost_answers > 0:
            self.lost_answers -= 1
            self.resting[order.id] = order
            raise OrderExchangeUnavailableError
        if self.limit_rejections:
            raise ExchangeRejectedOrderError(self.limit_rejections.pop(0))
        self.resting[order.id] = order

    def limit_order_state(self, access: TradingAccess, order: LimitOrder) -> LimitOrderState | None:
        self.signers.append(access)
        self.lookups.append(order.id)
        execution = self.executions.get(order.id)
        if execution is None and order.id not in self.resting and order.id not in self.limit_cancelled:
            return None
        return LimitOrderState(execution, resting=order.id in self.resting)

    def cancel_limit_order(self, access: TradingAccess, order: LimitOrder) -> None:
        self.signers.append(access)
        self._require_reachable()
        if self.resting.pop(order.id, None) is not None:
            self.limit_cancelled.append(order.id)

    def fill_limit(self, order: LimitOrder, size: Decimal, access: TradingAccess | None = None) -> None:
        """Someone takes the size from the order on the book, at its price: what is left of it keeps waiting. With the
        account of the order, its position moves by what was taken now, as the exchange shows it after.
        """
        before = self.executions.get(order.id)
        taken = size if before is None else size - before.filled_size
        pnl = self._realized(access, order, size, order.price) if order.reduce_only else Decimal(0)
        self.executions[order.id] = Execution(size, order.price, LIMIT_FEE, pnl, EXECUTED_AT)
        if size >= order.size:
            del self.resting[order.id]
        if access is not None:
            self._move_position(access, order, Execution(taken, order.price, LIMIT_FEE, pnl, EXECUTED_AT))

    def _execute(self, access: TradingAccess, order: MarketOrder) -> Execution:
        price = self.markets[order.coin].mid_price * self.price_impact
        size = order.size * self.fill_ratio
        fee = (size * price * FEE_RATE).quantize(Decimal("0.000001"))
        if self.fill_at is not None:
            price, fee = self.fill_at
        realized = self._realized(access, order, size, price) if order.reduce_only else Decimal(0)
        execution = Execution(size, price, fee, realized, EXECUTED_AT)
        self.executions[order.id] = execution
        self._move_position(access, order, execution)
        for observer in self.observers:
            observer(access, order, execution)
        return execution

    def _realized(
        self, access: TradingAccess | None, order: MarketOrder | LimitOrder, size: Decimal, price: Decimal
    ) -> Decimal:
        """The PnL a closing realizes: the one fixed, or what the price moved since the opening on the size closed."""
        if self.realized_on_close is not None:
            return self.realized_on_close
        held = None if access is None else self.positions.get((access.value("account_address"), order.coin))
        if held is None:
            return Decimal(0)
        moved = price - held.entry_price
        return size * (moved if held.direction is Direction.LONG else -moved)

    def _move_position(self, access: TradingAccess, order: MarketOrder | LimitOrder, execution: Execution) -> None:
        size, price = execution.filled_size, execution.average_price
        key = (access.value("account_address"), order.coin)
        current = self.positions.get(key)
        if order.reduce_only and current is not None:
            remaining = current.size - size
            if remaining > 0:
                self.positions[key] = replace(current, size=remaining)
            else:
                del self.positions[key]
            return
        held = Decimal(0) if current is None else current.size
        entry_price = price if current is None else current.entry_price
        if current is not None and current.direction is not order.direction:
            self._net(key, current, order, execution)
            return
        self.positions[key] = HeldPosition(
            order.coin, order.direction, held + size, self.leverages.get(key, 1), entry_price
        )

    def _net(
        self, key: tuple[str, str], current: HeldPosition, order: MarketOrder | LimitOrder, execution: Execution
    ) -> None:
        """An order of the other side, not reduce only, moves the one net position of the account (R1.1.10)."""
        remaining = current.size - execution.filled_size
        if remaining > 0:
            self.positions[key] = replace(current, size=remaining)
        elif remaining < 0:
            leverage, price = self.leverages.get(key, 1), execution.average_price
            self.positions[key] = HeldPosition(order.coin, order.direction, -remaining, leverage, price)
        else:
            del self.positions[key]

    def _fail_reading(self) -> None:
        if self.unreached_readings > 0:
            self.unreached_readings -= 1
            raise OrderExchangeUnavailableError

    def _require_reachable(self) -> None:
        exhausted = self.unreachable_after_orders is not None and len(self.executions) >= self.unreachable_after_orders
        if not self.reachable or exhausted:
            raise OrderExchangeUnavailableError
