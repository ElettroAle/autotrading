"""R6.3.4: an order at limit on the simulated account waits at its price and executes only when a real trade went beyond
it (ADR ordini-a-limite-del-simulato-eseguiti-sugli-scambi-reali). The orders go on the book through the use case the
cycle puts its orders at limit with, which reads the market with its order book from the fake order exchange, as
Hyperliquid mainnet is for the installation; the one order whose price would cross the book goes to the simulated
exchange with the market read just before, as that use case hands it over. The real trades are those of the fake
reading of the real market, and a round of the worker executes the orders on them before it settles the positions.
"""

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from autotrading.application.orders.errors import ExchangeRejectedOrderError
from autotrading.application.orders.place_waiting_order import PlaceWaitingOrderCommand
from autotrading.application.orders.sending import RetriedCalls
from autotrading.domain.accounts.account import Account
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.flow_link import FlowLink
from autotrading.domain.orders.limit_order import LimitOrder, LimitOrderState, LimitPlacement
from autotrading.domain.orders.market_depth import DepthLevel, MarketDepth
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.order import OrderOrigin, OrderSource
from autotrading.domain.orders.protection_kind import ProtectionKind
from autotrading.domain.orders.protection_order import ProtectionOrder
from autotrading.domain.orders.rejection import Rejection
from autotrading.domain.orders.simulation.simulated_limit_order import SimulatedLimitOrder
from autotrading.domain.orders.trading_access import TradingAccess
from autotrading.domain.orders.waiting_order import WaitingOrder
from tests.fakes.pause import FakePauseAdapter
from tests.fakes.simulated_exchange import SIMULATED, InMemorySimulatedExchangeAdapter
from tests.fakes.traded_range import minute_of
from tests.support.platform import Platform
from tests.support.retries import unlimited_retry
from tests.support.simulated_exchange_steps import *  # noqa: F403 - the steps of the simulated exchange, shared by the features
from tests.support.simulated_exchange_steps import book_of, simulated_account_of
from tests.support.simulated_trading_steps import real_price, settles

scenarios(
    "E6-piattaforma-e-operativita/F6.3-strumenti-di-prova/R6.3.4-ordini-a-limite-sul-simulato/worker/R6.3.4-ordini-a-limite-sul-simulato.feature"
)

# What Hyperliquid takes of the value of an order that waits on the book, as the reading of the real market declares it.
MAKER_FEE_RATE = Decimal("0.00015")
BALANCE = Decimal(1000)
LEVERAGE = 1
WAIT_MINUTES = 60
SIZE = Decimal("0.002")
STOP_PRICE = Decimal(88000)
# Enough on each side of the real book for every order of a scenario.
OFFERED = Decimal(1)
AMOUNT = r"[\d,]+"
SIDE = r"(?P<side>acquisto|vendita)"
BUY = "acquisto"
MINUTE = timedelta(minutes=1)
# The scenarios start inside a minute: what happens right after is still in it.
MID_MINUTE = datetime(2026, 12, 11, 9, 0, 20, tzinfo=UTC)


def amount(text: str) -> Decimal:
    return Decimal(text.replace(",", "."))


@dataclass
class Limits:
    """The orders at limit sent on the simulated account of anna, the last one being the one a scenario looks at, and
    what a scenario keeps to compare after its rounds.
    """

    platform: Platform
    flow_id: UUID = field(default_factory=uuid4)
    orders: list[LimitOrder] = field(default_factory=list)
    refusal: Rejection | None = None
    watched_before: datetime | None = None

    @property
    def account(self) -> Account:
        return simulated_account_of(self.platform, "anna")

    @property
    def access(self) -> TradingAccess:
        return TradingAccess.without_credentials(SIMULATED, self.account.id.value)

    @property
    def simulated(self) -> InMemorySimulatedExchangeAdapter:
        return self.platform.simulated_exchanges(self.account.tenant_id)[SIMULATED]

    @property
    def order(self) -> LimitOrder:
        assert self.orders, "no order at limit was sent"
        return self.orders[-1]

    @property
    def now(self) -> datetime:
        return self.platform.offers_simulated_exchange().now

    def state(self) -> LimitOrderState:
        state = self.simulated.limit_order_state(self.access, self.order)
        assert state is not None, "the simulated exchange does not know the order"
        return state

    def waiting(self) -> SimulatedLimitOrder:
        [waiting] = book_of(self.platform, "anna").orders
        return waiting

    def available_margin(self) -> Decimal:
        return book_of(self.platform, "anna").account.available_margin

    def passes(self, time: timedelta) -> None:
        self.platform.offers_simulated_exchange().now += time

    def place(self, direction: Direction, size: Decimal, price: Decimal, *, reduce_only: bool = False) -> None:
        """An order of the flow put at limit as the cycle puts it: at the best price of its own side of the real book,
        which is the price the scenario names.
        """
        position = self.simulated.position(self.access, "BTC")
        placement = (
            LimitPlacement.closing(position)
            if reduce_only and position is not None
            else LimitPlacement.opening("BTC", direction, size * price)
        )
        connections = self.platform.order_connections(self.account.tenant_id)
        command = PlaceWaitingOrderCommand(
            self.access,
            self.account.id.value,
            OrderSource(OrderOrigin.FLOW, flow=FlowLink(self.flow_id, self.now, "BTC")),
            LEVERAGE,
            placement,
            WAIT_MINUTES,
            None,
            RetriedCalls(unlimited_retry(FakePauseAdapter())),
            lambda: self.platform.order_exchange.order_market("BTC"),
        )
        placed = self.platform.place_waiting_orders(self.account.tenant_id, connections).execute(command)
        assert isinstance(placed, WaitingOrder), placed
        assert (placed.order.size, placed.order.price) == (size, price)
        self.orders.append(placed.order)

    def trade_then_round(self, price: Decimal) -> None:
        """A real trade in the minute after the one of now, then a round of the worker once that minute is over."""
        self.passes(MINUTE)
        self.platform.real_trades.trade("BTC", self.now, price)
        self.round_after_a_minute()

    def round_after_a_minute(self) -> None:
        self.passes(MINUTE)
        settles(self.platform)


@pytest.fixture
def limits(platform: Platform) -> Limits:
    platform.offers_simulated_exchange().now = MID_MINUTE
    return Limits(platform)


def direction_of(side: str) -> Direction:
    return Direction.LONG if side == BUY else Direction.SHORT


@given(
    parsers.re(
        rf"che il miglior prezzo in acquisto reale di BTC è (?P<bid>{AMOUNT}) USDC "
        rf"e il miglior prezzo in vendita è (?P<ask>{AMOUNT}) USDC"
    )
)
def real_best_prices(platform: Platform, bid: str, ask: str) -> None:
    exchange = platform.order_exchange
    best_bid, best_ask = amount(bid), amount(ask)
    exchange.markets["BTC"] = replace(
        exchange.markets["BTC"], mid_price=(best_bid + best_ask) / 2, maker_fee_rate=MAKER_FEE_RATE
    )
    exchange.depths["BTC"] = MarketDepth((DepthLevel(best_bid, OFFERED),), (DepthLevel(best_ask, OFFERED),))


@given(
    parsers.re(
        rf"un ordine di {SIDE} a limite di (?P<size>{AMOUNT}) BTC a (?P<price>{AMOUNT}) USDC "
        r"in attesa sul conto simulato"
    )
)
def order_waiting(limits: Limits, side: str, size: str, price: str) -> None:
    limits.place(direction_of(side), amount(size), amount(price))
    assert limits.state().resting


@given(parsers.re(rf"un ordine di acquisto a limite a (?P<price>{AMOUNT}) USDC in attesa sul conto simulato"))
def buy_waiting_at(limits: Limits, price: str) -> None:
    limits.place(Direction.LONG, SIZE, amount(price))
    assert limits.state().resting


@given("un ordine a limite in attesa sul conto simulato")
def an_order_waiting(limits: Limits, platform: Platform) -> None:
    [best_bid] = platform.order_exchange.depths["BTC"].bids
    limits.place(Direction.LONG, SIZE, best_bid.price)
    assert limits.state().resting


@given(parsers.re(rf"che sul mercato reale è avvenuto uno scambio di BTC a (?P<price>{AMOUNT}) USDC"))
def a_trade_happened(limits: Limits, platform: Platform, price: str) -> None:
    platform.real_trades.trade("BTC", limits.now, amount(price))


@given(parsers.re(rf'che "anna" ha un long di (?P<size>{AMOUNT}) BTC sul conto simulato'))
def holds_long_with_stop(limits: Limits, platform: Platform, size: str) -> None:
    """The long has its stop loss on the simulated exchange, as every position of a flow has."""
    order = MarketOrder.opening("BTC", Direction.LONG, amount(size), platform.slippage)
    limits.simulated.place_market_order(limits.access, order, platform.order_exchange.order_market("BTC"))
    limits.simulated.place(limits.access, ProtectionOrder("BTC", ProtectionKind.STOP_LOSS, Direction.LONG, STOP_PRICE))


@given(
    parsers.re(rf"un ordine di vendita a limite di (?P<size>{AMOUNT}) BTC che può solo ridurre la posizione, in attesa")
)
def reducing_sell_waiting(limits: Limits, platform: Platform, size: str) -> None:
    [best_ask] = platform.order_exchange.depths["BTC"].asks
    limits.place(Direction.LONG, amount(size), best_ask.price, reduce_only=True)
    assert limits.order.reduce_only
    assert not limits.order.is_buy
    assert limits.state().resting


@when(
    parsers.re(
        rf"un ordine di {SIDE} a limite di (?P<size>{AMOUNT}) BTC a (?P<price>{AMOUNT}) USDC "
        r"è messo sul conto simulato"
    )
)
def order_placed(limits: Limits, side: str, size: str, price: str) -> None:
    limits.place(direction_of(side), amount(size), amount(price))


@when(parsers.re(rf"subito dopo un ordine di acquisto a limite a (?P<price>{AMOUNT}) USDC è messo sul conto simulato"))
def placed_right_after(limits: Limits, price: str) -> None:
    limits.passes(timedelta(seconds=1))
    assert minute_of(limits.now) == minute_of(limits.now - timedelta(seconds=1))
    limits.place(Direction.LONG, SIZE, amount(price))


@when(parsers.re(rf"un ordine di acquisto a limite di BTC a (?P<price>{AMOUNT}) USDC è messo sul conto simulato"))
def crossing_order_placed(limits: Limits, platform: Platform, price: str) -> None:
    order = LimitOrder("BTC", Direction.LONG, SIZE, amount(price))
    limits.orders.append(order)
    with pytest.raises(ExchangeRejectedOrderError) as refused:
        limits.simulated.place_limit_order(limits.access, order, platform.order_exchange.order_market("BTC"))
    limits.refusal = Rejection.of(refused.value.exchange_message)


@when(parsers.re(rf"sul mercato reale avviene uno scambio di BTC a (?P<price>{AMOUNT}) USDC"))
def a_trade_happens(limits: Limits, price: str) -> None:
    limits.trade_then_round(amount(price))


@when("l'ordine è annullato")
def order_cancelled(limits: Limits) -> None:
    limits.simulated.cancel_limit_order(limits.access, limits.order)


@when("lo stop loss chiude la posizione")
def stop_loss_closes(limits: Limits, platform: Platform) -> None:
    real_price(platform, STOP_PRICE)
    limits.round_after_a_minute()
    assert book_of(platform, "anna").account.positions == ()


@when("gli scambi reali dell'asset non si riescono a leggere")
def trades_unreadable(limits: Limits, platform: Platform) -> None:
    """A trade that would execute the order happens, but the round cannot read it."""
    limits.watched_before = limits.waiting().watched_until
    platform.real_trades.unreadable.add("BTC")
    limits.trade_then_round(limits.order.price - 1)


@then(parsers.re(rf"l'ordine è in attesa con quantità eseguita (?P<filled>{AMOUNT})"))
def waiting_with_filled(limits: Limits, filled: str) -> None:
    state = limits.state()
    assert state.resting
    assert (Decimal(0) if state.execution is None else state.execution.filled_size) == amount(filled)


@then("il margine dell'ordine non è più disponibile")
def margin_committed(limits: Limits) -> None:
    assert limits.available_margin() == BALANCE - limits.order.value / LEVERAGE


@then(parsers.re(rf"l'ordine è eseguito per (?P<size>{AMOUNT}) BTC al prezzo (?P<price>{AMOUNT}) USDC"))
def executed_whole_at_its_price(limits: Limits, size: str, price: str) -> None:
    state = limits.state()
    assert not state.resting
    assert state.execution is not None
    assert (state.execution.filled_size, state.execution.average_price) == (amount(size), amount(price))


@then("la commissione è quella di chi offre liquidità sul valore eseguito")
def maker_fee_on_executed_value(limits: Limits) -> None:
    execution = limits.state().execution
    assert execution is not None
    assert execution.fee == execution.filled_size * execution.average_price * MAKER_FEE_RATE
    assert execution.fee > 0


@then("l'ordine resta in attesa")
def still_waiting(limits: Limits, platform: Platform) -> None:
    """The rounds did look at the real trades of the asset, and left the order where it was."""
    limits.round_after_a_minute()
    limits.round_after_a_minute()
    state = limits.state()
    assert [coin for coin, _ in platform.real_trades.readings][-2:] == ["BTC", "BTC"]
    assert state.resting
    assert state.execution is None


@then("l'ordine è rifiutato come sul mercato vero, perché sarebbe eseguito subito")
def refused_as_crossing(limits: Limits) -> None:
    assert limits.refusal is not None
    assert limits.refusal.crossed_book
    assert limits.simulated.limit_order_state(limits.access, limits.order) is None
    assert book_of(limits.platform, "anna").orders == ()


@then("l'ordine non è eseguito")
def not_executed(limits: Limits) -> None:
    state = limits.state()
    assert not state.resting
    assert state.execution is None
    assert book_of(limits.platform, "anna").account.positions == ()


@then("il suo margine torna disponibile")
def margin_free_again(limits: Limits) -> None:
    assert limits.available_margin() == BALANCE


@then("l'ordine a limite è annullato")
def limit_order_cancelled(limits: Limits) -> None:
    state = limits.state()
    assert not state.resting
    assert state.execution is None
    assert book_of(limits.platform, "anna").orders == ()


@then("l'ordine resta in attesa e la lettura riprende al giro successivo dallo stesso istante")
def waits_and_reads_again_from_the_same_instant(limits: Limits, platform: Platform) -> None:
    trades = platform.real_trades
    assert limits.state() == LimitOrderState(None, resting=True)
    assert limits.waiting().watched_until == limits.watched_before
    assert trades.readings[-1] == ("BTC", limits.watched_before)
    trades.unreadable.clear()
    limits.round_after_a_minute()
    assert trades.readings[-1] == ("BTC", limits.watched_before)
    assert limits.state().execution is not None
