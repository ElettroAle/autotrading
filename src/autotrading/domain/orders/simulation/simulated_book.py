from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from decimal import Decimal
from types import MappingProxyType

from autotrading.domain.margin_mode import MarginMode
from autotrading.domain.orders.client_order_id import ClientOrderId
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.errors import UnknownSimulatedProtectionError
from autotrading.domain.orders.funding_rate import HourlyFundingRate
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.protection_order import ActiveProtection, ProtectionOrder
from autotrading.domain.orders.simulation.simulated_account import SimulatedAccount
from autotrading.domain.orders.simulation.simulated_execution import SimulatedExecution
from autotrading.domain.orders.simulation.simulated_fill import SimulatedFill
from autotrading.domain.orders.simulation.simulated_funding import SimulatedFunding
from autotrading.domain.orders.simulation.simulated_limit_order import SimulatedLimitOrder
from autotrading.domain.orders.simulation.simulated_position import SimulatedPosition
from autotrading.domain.orders.traded_range import TradedRange

DEFAULT_LEVERAGE = 1


@dataclass(frozen=True, slots=True)
class SimulatedProtection:
    """A stop loss or take profit waiting on the simulated exchange, with the identifier the exchange gave it."""

    order_id: str
    order: ProtectionOrder

    @property
    def active(self) -> ActiveProtection:
        return ActiveProtection(self.order_id, self.order.kind, self.order.trigger_price)


@dataclass(frozen=True, slots=True)
class SettledFill:
    """A fill the settlement made on the real prices: of a protection or of an order at limit, with its client order
    id, or a liquidation.
    """

    fill: SimulatedFill
    client_order_id: ClientOrderId | None


@dataclass(frozen=True, slots=True)
class Settlement:
    book: SimulatedBook
    fills: tuple[SettledFill, ...]


@dataclass(frozen=True, slots=True)
class FundingSettlement:
    """The book after the funding of the hours due, and the payments it made."""

    book: SimulatedBook
    payments: tuple[SimulatedFunding, ...]


@dataclass(frozen=True, slots=True)
class Reset:
    """The book after a reset, the fills that closed its positions and the movement that brought the balance."""

    book: SimulatedBook
    fills: tuple[SimulatedFill, ...]
    movement: Decimal


@dataclass(frozen=True, slots=True)
class SimulatedBook:
    """Everything the simulated exchange keeps of one account: the virtual account, the leverage set on each asset, the
    protections waiting for their price (R6.3.2) and the orders at limit waiting at theirs, the first sent first
    (R6.3.4). The account always shows the margin those orders commit.
    """

    account: SimulatedAccount
    leverages: Mapping[str, int] = field(default_factory=dict)
    protections: tuple[SimulatedProtection, ...] = ()
    orders: tuple[SimulatedLimitOrder, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "leverages", MappingProxyType(dict(self.leverages)))
        committed = sum((waiting.committed_margin for waiting in self.orders), Decimal(0))
        object.__setattr__(self, "account", replace(self.account, committed_margin=committed))

    def with_leverage(self, coin: str, leverage: int, margin_mode: MarginMode = MarginMode.ISOLATED) -> SimulatedBook:
        """The leverage and the margin mode of the next openings on the asset, set together as on the exchange."""
        account = self.account.with_margin_mode(coin, margin_mode)
        return replace(self, account=account, leverages={**self.leverages, coin: leverage})

    def leverage_of(self, coin: str) -> int:
        """The leverage set on the asset, else the one of its open position, else one."""
        held = self.account.position_of(coin)
        return self.leverages.get(coin, DEFAULT_LEVERAGE if held is None else held.leverage)

    def executed(
        self, engine: SimulatedExecution, market: Market, order: MarketOrder, at: datetime
    ) -> tuple[SimulatedBook, SimulatedFill]:
        trade = engine.market_order(self.account, market, order, self.leverage_of(order.coin), at)
        return replace(self, account=_marked(trade.account, market))._with_reducible_orders(), trade.fill

    def executes(self, engine: SimulatedExecution, market: Market, order: MarketOrder, at: datetime) -> bool:
        """Whether executed would accept the order."""
        return engine.executes(self.account, market, order, self.leverage_of(order.coin), at)

    def with_limit_order(
        self, engine: SimulatedExecution, market: Market, order: LimitOrder, at: datetime
    ) -> SimulatedBook:
        """The order waiting at its price from the instant on, its margin committed. Raises as the engine does for an
        order the real exchange would refuse.
        """
        waiting = engine.limit_order(self.account, market, order, self.leverage_of(order.coin), at)
        return replace(self, orders=(*self.orders, waiting))

    def without_limit_order(self, order_id: ClientOrderId) -> SimulatedBook:
        """An order that waits no more, its margin free again; one not waiting is cancelled already."""
        return replace(self, orders=tuple(waiting for waiting in self.orders if waiting.id != order_id))

    def watched_since(self) -> Mapping[str, datetime]:
        """Each asset with an order waiting, with the oldest instant up to which its real trades were looked at."""
        since: dict[str, datetime] = {}
        for waiting in self.orders:
            since[waiting.coin] = min(waiting.watched_until, since.get(waiting.coin, waiting.watched_until))
        return since

    def traded(self, engine: SimulatedExecution, ranges: Mapping[str, TradedRange], at: datetime) -> Settlement:
        """Each waiting order on the real trades given for its asset: executed whole at its price when a trade went
        beyond it, else looked at up to where the reading is complete. An order whose asset has no reading stays as it
        is, and is read again from the same instant.
        """
        book: SimulatedBook = self
        fills: tuple[SettledFill, ...] = ()
        for waiting in self.orders:
            traded = ranges.get(waiting.coin)
            if traded is not None and book._waits(waiting.id):
                book, filled = book._traded_order(engine, waiting, traded, at)
                fills = (*fills, *filled)
        return Settlement(book, fills)

    def with_protection(self, protection: SimulatedProtection) -> SimulatedBook:
        return replace(self, protections=(*self.protections, protection))

    def without_protection(self, order_id: str) -> SimulatedBook:
        """Raises UnknownSimulatedProtectionError when it is not waiting: executed or cancelled already."""
        kept = tuple(protection for protection in self.protections if protection.order_id != order_id)
        if len(kept) == len(self.protections):
            raise UnknownSimulatedProtectionError(order_id)
        return replace(self, protections=kept)

    def active(self, coin: str) -> tuple[ActiveProtection, ...]:
        return tuple(protection.active for protection in self.protections if protection.order.asset == coin)

    def settled(self, engine: SimulatedExecution, markets: Mapping[str, Market], at: datetime) -> Settlement:
        """Each position on a market given: an isolated one liquidated when the price reached its liquidation, else
        closed by the first protection the price reached, else marked at the price. A closed position leaves no
        protection waiting. Then, at the prices read, the positions in common are liquidated all together when what
        guarantees them no longer covers their maintenance margin (ADR liquidazione-del-margine-in-comune-sul-simulato).
        """
        book: SimulatedBook = self
        fills: tuple[SettledFill, ...] = ()
        for position in self.account.positions:
            market = markets.get(position.coin)
            if market is not None:
                book, settled = book._settled_position(engine, position, market, at)
                fills = (*fills, *settled)
        book, liquidated = book._liquidated_in_common(engine, at)
        return Settlement(book, (*fills, *liquidated))

    def funding_due_since(self) -> Mapping[str, datetime]:
        """Each asset with a position open, with the last hour whose funding it settled (R6.3.5)."""
        return {position.coin: position.funded_until for position in self.account.positions}

    def funded(
        self, rates: Mapping[str, Sequence[HourlyFundingRate]], markets: Mapping[str, Market]
    ) -> FundingSettlement:
        """Each position paid or paying the funding of every hour after its last one settled with a rate given, on its
        value at the price of the market given: the payments move the virtual balance, not the margin of the position,
        so its liquidation price stays (R6.3.5, ADR funding-orario-del-conto-simulato-dai-tassi-reali). A position whose
        asset has no rate due or no market waits for a next round, from the same hour.
        """
        book: SimulatedBook = self
        payments: tuple[SimulatedFunding, ...] = ()
        for position in self.account.positions:
            due, market = position.due(rates.get(position.coin, ())), markets.get(position.coin)
            if due and market is not None:
                book, paid = book._funded_position(position, due, market.mid_price)
                payments = (*payments, *paid)
        return FundingSettlement(book, payments)

    def reset(self, balance: Decimal, at: datetime) -> Reset:
        """Every position closed at its last price without fee, every protection and leverage gone, then the balance
        brought to the one given by a movement, so the history explains it (R6.3.2).
        """
        fills = tuple(_closed_at_mark(position, at) for position in self.account.positions)
        realized = sum((fill.realized_pnl for fill in fills), Decimal(0))
        movement = balance - (self.account.balance + realized)
        return Reset(SimulatedBook(SimulatedAccount(balance)), fills, movement)

    def _settled_position(
        self, engine: SimulatedExecution, position: SimulatedPosition, market: Market, at: datetime
    ) -> tuple[SimulatedBook, tuple[SettledFill, ...]]:
        if not position.in_common and position.liquidated_at(market.mid_price):
            trade = engine.liquidation(self.account, position, at)
            return self._closed(trade.account, position.coin), (SettledFill(trade.fill, None),)
        hits = tuple(
            protection
            for protection in self.protections
            if protection.order.asset == position.coin
            # A protection of the other side, of a position that turned, has nothing to close.
            and protection.order.closing_direction is position.direction
            and protection.order.reached_by(market.mid_price)
        )
        if not hits:
            return replace(self, account=_marked(self.account, market)), ()
        book: SimulatedBook = self
        fills: tuple[SettledFill, ...] = ()
        for hit in hits:
            if book.account.position_of(position.coin) is None:
                break
            book, filled = book._executed_protection(engine, market, hit, at)
            fills = (*fills, filled)
        return book, fills

    def _executed_protection(
        self, engine: SimulatedExecution, market: Market, hit: SimulatedProtection, at: datetime
    ) -> tuple[SimulatedBook, SettledFill]:
        """The protection executed: it leaves, and with it every other one once the position is gone."""
        trade = engine.protection(self.account, market, hit.order, at)
        filled = SettledFill(trade.fill, hit.order.client_order_id)
        coin = hit.order.asset
        if trade.account.position_of(coin) is None:
            return self._closed(trade.account, coin), filled
        rest = replace(self, account=_marked(trade.account, market)).without_protection(hit.order_id)
        return rest, filled

    def _liquidated_in_common(
        self, engine: SimulatedExecution, at: datetime
    ) -> tuple[SimulatedBook, tuple[SettledFill, ...]]:
        if not self.account.common_liquidated:
            return self, ()
        book: SimulatedBook = self
        fills: tuple[SettledFill, ...] = ()
        # The gains first: the balance that is spared is what all of them together leave.
        for position in sorted(self.account.common_positions, key=_unrealized_pnl, reverse=True):
            trade = engine.common_liquidation(book.account, position, at)
            book = book._closed(trade.account, position.coin)
            fills = (*fills, SettledFill(trade.fill, None))
        return book, fills

    def _funded_position(
        self, position: SimulatedPosition, due: Sequence[HourlyFundingRate], price: Decimal
    ) -> tuple[SimulatedBook, tuple[SimulatedFunding, ...]]:
        paid = tuple(SimulatedFunding(position.coin, position.funding(rate.rate, price), rate.paid_at) for rate in due)
        funded = replace(position, funded_until=due[-1].paid_at)
        moved = sum((payment.amount for payment in paid), Decimal(0))
        return replace(self, account=self.account.with_position(position.coin, funded).moved(moved)), paid

    def _closed(self, account: SimulatedAccount, coin: str) -> SimulatedBook:
        kept = tuple(protection for protection in self.protections if protection.order.asset != coin)
        return replace(self, account=account, protections=kept)._with_reducible_orders()

    def _traded_order(
        self, engine: SimulatedExecution, waiting: SimulatedLimitOrder, traded: TradedRange, at: datetime
    ) -> tuple[SimulatedBook, tuple[SettledFill, ...]]:
        if not waiting.reached_by(traded):
            watched = tuple(held.watched(traded) if held.id == waiting.id else held for held in self.orders)
            return replace(self, orders=watched), ()
        rest = self.without_limit_order(waiting.id)
        trade = engine.limit_fill(rest.account, waiting, at)
        return replace(rest, account=trade.account)._with_reducible_orders(), (SettledFill(trade.fill, waiting.id),)

    def _waits(self, order_id: ClientOrderId) -> bool:
        return any(waiting.id == order_id for waiting in self.orders)

    def _with_reducible_orders(self) -> SimulatedBook:
        """An order that only reduces a position cancels itself once the position is gone: closed by a protection, a
        liquidation, an order at the market or another order at limit (R6.3.4).
        """
        kept = tuple(
            waiting
            for waiting in self.orders
            if not waiting.has_nothing_to_reduce(self.account.position_of(waiting.coin))
        )
        return replace(self, orders=kept)


def _unrealized_pnl(position: SimulatedPosition) -> Decimal:
    return position.unrealized_pnl(position.mark)


def _closed_at_mark(position: SimulatedPosition, at: datetime) -> SimulatedFill:
    return SimulatedFill(
        coin=position.coin,
        is_buy=position.direction is Direction.SHORT,
        size=position.size,
        price=position.mark,
        fee=Decimal(0),
        realized_pnl=position.unrealized_pnl(position.mark),
        start_position=position.signed_size,
        liquidation=False,
        executed_at=at,
    )


def _marked(account: SimulatedAccount, market: Market) -> SimulatedAccount:
    held = account.position_of(market.coin)
    if held is None:
        return account
    return account.with_position(market.coin, replace(held, mark_price=market.mid_price))
