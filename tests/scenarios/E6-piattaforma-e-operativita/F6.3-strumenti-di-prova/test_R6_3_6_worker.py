"""R6.3.6: the margin an opening of a flow is sent with, on the use case the cycle sends its orders with, and the
liquidation of the simulated account on the settlement of a round (ADR margine-isolato-o-in-comune-scelto-per-conto, ADR
liquidazione-del-margine-in-comune-sul-simulato). The real market is the market of the fake order exchange.
"""

from dataclasses import dataclass, field, replace
from decimal import Decimal
from uuid import uuid4

import pytest
from pytest_bdd import given, scenarios, then, when

from autotrading.application.orders.execute_flow_orders import ExecuteFlowOrdersCommand
from autotrading.domain.accounts.account import Account
from autotrading.domain.flows.account_reference import AccountReference
from autotrading.domain.flows.ledger import Execution
from autotrading.domain.margin_mode import MarginMode
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.flow_order import FlowOpening
from autotrading.domain.orders.protection_request import ProtectionRequest
from autotrading.domain.orders.simulation.simulated_account import SimulatedAccount
from tests.fakes.simulated_exchange import SIMULATED
from tests.support.margin_mode_steps import chooses_margin
from tests.support.platform import HYPERLIQUID, Platform, registration
from tests.support.simulated_exchange_steps import book_of, register_simulated, simulated_account_of
from tests.support.simulated_trading_steps import charge_taker_fee, flow_orders, settles

scenarios(
    "E6-piattaforma-e-operativita/F6.3-strumenti-di-prova/R6.3.6-margine-in-comune-tra-le-posizioni-di-un-conto/worker/R6.3.6-margine-in-comune-tra-le-posizioni-di-un-conto.feature"
)

USER = "anna"
# A tenth of the value as margin: a fall of more than a tenth of the price loses more than the margin.
LEVERAGE = 10
NO_PROTECTION = ProtectionRequest(None, None, Decimal(0), None)


@dataclass
class Trading:
    """The account of the scenario, the asset its flow opens on and the margin at risk."""

    account: Account | None = None
    # The address of the account on the exchange that moves funds, which the fake keeps the margins by.
    address: str = ""
    asset: str = "BTC"
    balance_before: Decimal = Decimal(0)
    margins_at_risk: dict[str, Decimal] = field(default_factory=dict)

    def on(self) -> Account:
        assert self.account is not None, "the scenario has no account"
        return self.account


@pytest.fixture
def platform() -> Platform:
    platform = Platform()
    platform.offers_simulated_exchange()
    charge_taker_fee(platform)
    return platform


@pytest.fixture
def trading() -> Trading:
    return Trading()


def exchange_account(platform: Platform, trading: Trading) -> Account:
    credentials = platform.accepted_credentials()
    platform.register_account(USER, registration("test-1", HYPERLIQUID, credentials))
    trading.address = credentials.value("account_address")
    return platform.account_named(USER, "test-1")


def simulated_account(platform: Platform, balance: int, margin_mode: MarginMode) -> Account:
    register_simulated(platform, USER, Decimal(balance))
    chooses_margin(platform, USER, simulated_account_of(platform, USER), margin_mode)
    return simulated_account_of(platform, USER)


def opens(platform: Platform, account: Account, asset: str, value: int) -> None:
    opening = FlowOpening(asset, Direction.LONG, Decimal(value), LEVERAGE, NO_PROTECTION)
    command = ExecuteFlowOrdersCommand(account.id.value, uuid4(), platform.offers_simulated_exchange().now, (opening,))
    [order] = flow_orders(platform, account.tenant_id).execute(command).orders
    assert order.execution is not None, order


def real_price(platform: Platform, asset: str, price: Decimal) -> None:
    markets = platform.order_exchange.markets
    markets[asset] = replace(markets[asset], mid_price=price)


def sent_margin(platform: Platform, trading: Trading) -> MarginMode:
    return platform.order_exchange.margins[trading.address, trading.asset]


def held(platform: Platform) -> SimulatedAccount:
    return book_of(platform, USER).account


def executions(platform: Platform, trading: Trading) -> tuple[Execution, ...]:
    simulated = platform.simulated_exchanges(trading.on().tenant_id)[SIMULATED]
    return simulated.since(AccountReference.without_credentials(trading.on().id.value), None).executions


def opens_two_positions(platform: Platform, trading: Trading, balance: int, value: int) -> None:
    trading.account = simulated_account(platform, balance, MarginMode.CROSS)
    opens(platform, trading.account, "BTC", value)
    opens(platform, trading.account, "ETH", value)


# Given


@given("un conto su cui l'utente non ha scelto il margine")
def account_without_a_choice(platform: Platform, trading: Trading) -> None:
    trading.account = exchange_account(platform, trading)


@given("un conto senza posizioni aperte né ordini in attesa")
def idle_account(platform: Platform, trading: Trading) -> None:
    trading.account = exchange_account(platform, trading)


@given("un conto con margine in comune e un asset che l'exchange ammette solo con margine isolato")
def common_account_and_isolated_asset(platform: Platform, trading: Trading) -> None:
    trading.account = exchange_account(platform, trading)
    chooses_margin(platform, USER, trading.account, MarginMode.CROSS)
    trading.asset = "ETH"
    markets = platform.order_exchange.markets
    markets["ETH"] = replace(markets["ETH"], isolated_only=True)


@given("un conto simulato con margine in comune e due posizioni, una in perdita oltre il suo margine")
def two_positions_one_beyond_its_margin(platform: Platform, trading: Trading) -> None:
    opens_two_positions(platform, trading, balance=1000, value=100)
    real_price(platform, "BTC", Decimal(70000))
    position = held(platform).position_of("BTC")
    assert position is not None
    assert -position.unrealized_pnl(Decimal(70000)) > position.margin


@given("il valore del conto sopra il margine di mantenimento delle posizioni in comune")
def value_above_maintenance(platform: Platform) -> None:
    account = held(platform)
    btc = account.position_of("BTC")
    assert btc is not None
    moved = account.with_position("BTC", replace(btc, mark_price=Decimal(70000)))
    assert moved.common_value > moved.common_maintenance


@given("un conto simulato con margine in comune")
def common_simulated_account(platform: Platform, trading: Trading) -> None:
    opens_two_positions(platform, trading, balance=100, value=400)


@given("un conto simulato con margine isolato")
def isolated_simulated_account(platform: Platform, trading: Trading) -> None:
    trading.account = simulated_account(platform, 1000, MarginMode.ISOLATED)
    opens(platform, trading.account, "BTC", 100)
    opens(platform, trading.account, "ETH", 100)


# When


@when("un flusso apre una posizione")
def flow_opens(platform: Platform, trading: Trading) -> None:
    opens(platform, trading.on(), trading.asset, 100)


@when("l'utente sceglie il margine in comune e un flusso apre una posizione")
def chooses_common_margin_and_flow_opens(platform: Platform, trading: Trading) -> None:
    chooses_margin(platform, USER, trading.on(), MarginMode.CROSS)
    opens(platform, trading.on(), trading.asset, 100)


@when("un flusso apre una posizione su quell'asset")
def flow_opens_on_that_asset(platform: Platform, trading: Trading) -> None:
    opens(platform, trading.on(), trading.asset, 100)


@when("la simulazione legge i prezzi")
def simulation_reads_the_prices(platform: Platform) -> None:
    settles(platform)


@when("il valore che garantisce le posizioni in comune scende al loro margine di mantenimento")
def value_falls_to_maintenance(platform: Platform, trading: Trading) -> None:
    trading.balance_before = held(platform).balance
    real_price(platform, "BTC", Decimal(60000))
    real_price(platform, "ETH", Decimal(3000))
    settles(platform)


@when("il prezzo di un asset raggiunge il prezzo di liquidazione della sua posizione")
def price_reaches_liquidation(platform: Platform, trading: Trading) -> None:
    trading.balance_before = held(platform).balance
    position = held(platform).position_of("BTC")
    assert position is not None
    trading.margins_at_risk["BTC"] = position.margin
    real_price(platform, "BTC", position.liquidation_price)
    settles(platform)


# Then


@then("la posizione ha margine isolato")
def isolated_position(platform: Platform, trading: Trading) -> None:
    assert sent_margin(platform, trading) is MarginMode.ISOLATED


@then("la posizione ha margine in comune")
def common_position(platform: Platform, trading: Trading) -> None:
    assert sent_margin(platform, trading) is MarginMode.CROSS


@then("nessuna posizione è chiusa")
def nothing_closed(platform: Platform) -> None:
    assert [position.coin for position in held(platform).positions] == ["BTC", "ETH"]


@then("tutte le posizioni in comune sono chiuse ai prezzi letti")
def all_closed_at_the_prices_read(platform: Platform, trading: Trading) -> None:
    closing = {execution.asset: execution.price for execution in executions(platform, trading)[2:]}
    assert held(platform).positions == ()
    assert closing == {"BTC": Decimal(60000), "ETH": Decimal(3000)}


@then("lo storico le riporta come liquidate")
def history_says_liquidated(platform: Platform, trading: Trading) -> None:
    assert [execution.liquidation for execution in executions(platform, trading)[2:]] == [True, True]


@then("il saldo del conto non scende sotto zero")
def balance_not_below_zero(platform: Platform, trading: Trading) -> None:
    losses = sum((execution.realized_pnl for execution in executions(platform, trading)[2:]), Decimal(0))
    assert held(platform).balance == 0
    assert losses == -trading.balance_before


@then("è chiusa solo quella posizione e perde al più il suo margine")
def only_that_position_closed(platform: Platform, trading: Trading) -> None:
    lost = trading.balance_before - held(platform).balance
    assert [position.coin for position in held(platform).positions] == ["ETH"]
    assert 0 < lost <= trading.margins_at_risk["BTC"]
