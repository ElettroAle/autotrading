"""R6.3.3: an order at the market on the simulated account executes at the average price of the levels of the real order
book that would fill it (ADR prezzo-di-esecuzione-del-simulato-dal-libro-ordini-reale). The openings go through the use
case the cycle sends its orders with and the closing through the manual command of the worker: both read the market for
the order, with the book, from the fake order exchange, as Hyperliquid mainnet is for the installation. The stop loss
comes from the settlement of a round, which reads the market without the book.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from autotrading.application.orders.close_exchange_position import CloseExchangePositionCommand
from autotrading.application.orders.execute_flow_orders import ExecuteFlowOrdersCommand
from autotrading.domain.flows.account_reference import AccountReference
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.execution import Execution
from autotrading.domain.orders.flow_order import FlowOpening
from autotrading.domain.orders.market_depth import DepthLevel, MarketDepth
from autotrading.domain.orders.order import Order, OrderOrigin, OrderSource
from autotrading.domain.orders.protection_request import ProtectionRequest
from autotrading.domain.orders.slippage import Slippage
from tests.fakes.simulated_exchange import SIMULATED
from tests.support.closings_of_exchange import ordered
from tests.support.platform import Platform
from tests.support.simulated_exchange_steps import *  # noqa: F403 - the steps of the simulated exchange, shared by the features
from tests.support.simulated_exchange_steps import book_of, simulated_account_of
from tests.support.simulated_trading_steps import *  # noqa: F403 - the steps of the orders on the simulated exchange
from tests.support.simulated_trading_steps import TAKER_FEE_RATE, charge_taker_fee, flow_orders

scenarios(
    "E6-piattaforma-e-operativita/F6.3-strumenti-di-prova/R6.3.3-prezzo-simulato-dal-libro-ordini/worker/R6.3.3-prezzo-simulato-dal-libro-ordini.feature"
)

PLANNED_AT = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)
DEFAULT_STOP_PERCENT = Decimal(5)
LEVERAGE = 1
AMOUNT = r"[\d,]+"
LEVELS = rf"{AMOUNT} BTC a {AMOUNT} USDC(?: e {AMOUNT} BTC a {AMOUNT} USDC)*"
LEVEL = parsers.re(rf"(?P<size>{AMOUNT}) BTC a (?P<price>{AMOUNT}) USDC")


def amount(text: str) -> Decimal:
    return Decimal(text.replace(",", "."))


@dataclass
class Trading:
    """The orders sent on the simulated account of anna, the last one being the one a scenario looks at."""

    flow_id: UUID = field(default_factory=uuid4)
    orders: list[Order] = field(default_factory=list)

    def execution(self) -> Execution:
        assert self.orders, "no order was sent"
        execution = self.orders[-1].execution
        assert execution is not None, self.orders[-1]
        return execution


@pytest.fixture
def trading(platform: Platform) -> Trading:
    charge_taker_fee(platform)
    return Trading()


def levels_of(text: str) -> tuple[DepthLevel, ...]:
    return tuple(DepthLevel(amount(found["price"]), amount(found["size"])) for found in LEVEL.regex.finditer(text))


def offers(platform: Platform, side: str, levels: tuple[DepthLevel, ...]) -> None:
    depths = platform.order_exchange.depths
    held = depths.get("BTC", MarketDepth((), ()))
    depths["BTC"] = MarketDepth(levels, held.asks) if side == "acquisto" else MarketDepth(held.bids, levels)


def buys(platform: Platform, trading: Trading, size: Decimal, stop: Decimal | None = None) -> None:
    """A long opened as a cycle opens it, for the value the size is worth at the real price."""
    account = simulated_account_of(platform, "anna")
    value = size * platform.order_exchange.markets["BTC"].mid_price
    protection = ProtectionRequest(stop, None, DEFAULT_STOP_PERCENT, None)
    opening = FlowOpening("BTC", Direction.LONG, value, LEVERAGE, protection)
    command = ExecuteFlowOrdersCommand(account.id.value, trading.flow_id, PLANNED_AT, (opening,))
    outcome = flow_orders(platform, account.tenant_id).execute(command)
    trading.orders.extend(outcome.orders)
    assert trading.execution().filled_size == size


@given(parsers.re(rf"che lo slippage dell'installazione per il simulato è (?P<percent>{AMOUNT})%"))
def installation_slippage(platform: Platform, percent: str) -> None:
    platform.simulation_slippage = Slippage.percent(amount(percent))


@given(
    parsers.re(rf"che il libro ordini reale di BTC offre in (?P<side>vendita|acquisto) (?:solo )?(?P<levels>{LEVELS})")
)
def real_book_offers(platform: Platform, side: str, levels: str) -> None:
    offers(platform, side, levels_of(levels))


@given("che il mercato di BTC è letto senza libro ordini")
def market_without_book(platform: Platform) -> None:
    platform.order_exchange.depths.pop("BTC", None)
    assert platform.order_exchange.order_market("BTC").depth is None


@given(parsers.re(rf'che "anna" ha un long di (?P<size>{AMOUNT}) BTC sul conto simulato'))
def holds_long(platform: Platform, trading: Trading, size: str) -> None:
    buys(platform, trading, amount(size))


@given(
    parsers.re(
        rf'che "anna" ha un long di (?P<size>{AMOUNT}) BTC sul conto simulato con stop loss a (?P<stop>\d+) USDC'
    )
)
def holds_long_with_stop(platform: Platform, trading: Trading, size: str, stop: str) -> None:
    buys(platform, trading, amount(size), Decimal(stop))
    assert book_of(platform, "anna").active("BTC")


@when(parsers.re(rf"un ordine di acquisto di (?P<size>{AMOUNT}) BTC è eseguito sul conto simulato"))
def buy_executed(platform: Platform, trading: Trading, size: str) -> None:
    buys(platform, trading, amount(size))


@when(
    parsers.re(
        rf"un ordine di acquisto di (?P<size>{AMOUNT}) BTC con scostamento massimo (?P<percent>{AMOUNT})% "
        r"è eseguito sul conto simulato"
    )
)
def buy_executed_within(platform: Platform, trading: Trading, size: str, percent: str) -> None:
    platform.slippage = Slippage.percent(amount(percent))
    buys(platform, trading, amount(size))


@when("la posizione è chiusa a mercato")
def closed_at_market(platform: Platform, trading: Trading) -> None:
    account = simulated_account_of(platform, "anna")
    command = CloseExchangePositionCommand(account.id.value, "BTC", OrderSource(OrderOrigin.MANUAL, user_id="anna"))
    closing = platform.worker_for(account.tenant_id).close_exchange_position.execute(command)
    trading.orders.append(ordered(closing).order)


@then(parsers.re(r"il prezzo di esecuzione è (?P<price>\d+) USDC"))
def executed_at(trading: Trading, price: str) -> None:
    assert trading.execution().average_price == Decimal(price)


@then("la commissione è calcolata sul valore eseguito a quel prezzo")
def fee_on_executed_value(trading: Trading) -> None:
    execution = trading.execution()
    assert execution.fee == execution.filled_size * execution.average_price * TAKER_FEE_RATE
    assert execution.fee > 0


@then("la parte oltre i livelli letti è eseguita all'ultimo livello mosso dello slippage dell'installazione")
def beyond_the_levels(platform: Platform, trading: Trading) -> None:
    execution = trading.execution()
    [last] = platform.order_exchange.depths["BTC"].asks
    beyond = (execution.filled_size - last.size) * last.price * (1 + platform.simulation_slippage.fraction)
    assert execution.filled_size > last.size
    assert execution.filled_size * execution.average_price == last.size * last.price + beyond


@then(parsers.re(r"la posizione si chiude a (?P<price>\d+) USDC"))
def position_closed_at(platform: Platform, price: str) -> None:
    account = simulated_account_of(platform, "anna")
    simulated = platform.simulated_exchanges(account.tenant_id)[SIMULATED]
    closing = simulated.since(AccountReference.without_credentials(account.id.value), None).executions[-1]
    assert simulated.book_of(account.id.value).account.positions == ()
    assert closing.price == Decimal(price)
