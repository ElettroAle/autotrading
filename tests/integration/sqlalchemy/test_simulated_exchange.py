"""The simulated exchange in PostgreSQL: the accounts with a virtual balance, their positions, protections and history
in tables of their own under row level security, kept through a restart (R6.3.2, ADR
exchange-simulato-con-porte-di-lettura-e-scrittura); the orders at limit waiting in a table of their own, executed on
the real trades handed over (R6.3.4, ADR ordini-a-limite-del-simulato-eseguiti-sugli-scambi-reali); the funding of the
positions paid once per hour on the real rates handed over (R6.3.5, ADR
funding-orario-del-conto-simulato-dai-tassi-reali).
"""

from dataclasses import replace
from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import Engine, inspect, text

from autotrading.adapters.outbound.sqlalchemy.simulated_exchange import SqlAlchemySimulatedExchangeAdapter
from autotrading.adapters.outbound.sqlalchemy.tenant_repository import SqlAlchemyTenantRepositoryAdapter
from autotrading.application.accounts.errors import AccountNotFoundError, ExchangeRejectedCredentialsError
from autotrading.application.flows.errors import FlowCredentialsRefusedError
from autotrading.application.orders.errors import ExchangeRejectedOrderError
from autotrading.domain.accounts.account_id import AccountId
from autotrading.domain.accounts.credentials import Credentials
from autotrading.domain.accounts.virtual_balance import VirtualBalance
from autotrading.domain.flows.account_reference import AccountReference
from autotrading.domain.flows.capital_history import TransferDirection
from autotrading.domain.flows.cycle_access import CycleAccess
from autotrading.domain.flows.statistics_period import TimeWindow
from autotrading.domain.margin_mode import MarginMode
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.funding_rate import HourlyFundingRate
from autotrading.domain.orders.limit_order import LimitOrder, LimitOrderState
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.market_depth import DepthLevel, MarketDepth
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.protection_kind import ProtectionKind
from autotrading.domain.orders.protection_order import ProtectionOrder
from autotrading.domain.orders.rejection import Rejection
from autotrading.domain.orders.simulation.simulated_execution import SimulatedExecution
from autotrading.domain.orders.slippage import Slippage
from autotrading.domain.orders.traded_range import TradedRange, TradedSpan
from autotrading.domain.orders.trading_access import TradingAccess
from autotrading.domain.tenancy.tenant import Tenant
from autotrading.domain.tenancy.tenant_id import TenantId
from autotrading.domain.tenancy.user_id import UserId

pytestmark = pytest.mark.integration

SIMULATED = "simulato"
EXECUTION = SimulatedExecution(Slippage.percent(Decimal("0.1")))
MARKET_ORDER_FEE_RATE = Decimal("0.00045")
SLIPPAGE = Slippage.percent(Decimal(1))


def btc_at(price: Decimal) -> Market:
    return Market(
        "BTC",
        max_leverage=40,
        size_decimals=5,
        mid_price=price,
        min_order_value=Decimal(10),
        taker_fee_rate=Decimal("0.00045"),
    )


def new_tenant(database: Engine) -> TenantId:
    tenant = Tenant.found_for(UserId(f"oid-{AccountId.new().value}"))
    SqlAlchemyTenantRepositoryAdapter(database).add(tenant)
    return tenant.id


def opened_account(
    database: Engine, balance: Decimal = Decimal(1000)
) -> tuple[SqlAlchemySimulatedExchangeAdapter, AccountId]:
    simulated = SqlAlchemySimulatedExchangeAdapter(database, new_tenant(database), EXECUTION, MARKET_ORDER_FEE_RATE)
    account_id = AccountId.new()
    simulated.open(account_id, VirtualBalance(balance))
    return simulated, account_id


def access_of(account_id: AccountId) -> TradingAccess:
    return TradingAccess.without_credentials(SIMULATED, account_id.value)


def long_btc(
    simulated: SqlAlchemySimulatedExchangeAdapter, account_id: AccountId, price: Decimal = Decimal(90000)
) -> MarketOrder:
    order = MarketOrder.opening("BTC", Direction.LONG, Decimal("0.002"), SLIPPAGE)
    simulated.set_leverage(access_of(account_id), "BTC", 2, MarginMode.ISOLATED)
    simulated.place_market_order(access_of(account_id), order, btc_at(price))
    return order


def a_stop(price: Decimal) -> ProtectionOrder:
    return ProtectionOrder("BTC", ProtectionKind.STOP_LOSS, Direction.LONG, price)


def test_an_opened_account_reads_its_virtual_balance_as_the_first_deposit(database: Engine) -> None:
    simulated, account_id = opened_account(database)

    state = simulated.read_state(Credentials.without_fields(account_id))
    [deposit] = simulated.transfers(AccountReference.without_credentials(account_id.value), TimeWindow())

    assert (state.balance.amount, state.balance.currency, state.positions) == (Decimal(1000), "USDC", ())
    assert (deposit.direction, deposit.amount) == (TransferDirection.DEPOSIT, Decimal(1000))


def test_an_order_executes_at_the_market_read_and_is_found_again_by_its_client_order_id(database: Engine) -> None:
    simulated, account_id = opened_account(database)

    order = long_btc(simulated, account_id)

    found = simulated.find_order(access_of(account_id), order)
    held = simulated.position(access_of(account_id), "BTC")
    assert found is not None
    assert found.average_price == Decimal(90000) * Decimal("1.001")
    assert found.fee > 0
    assert held is not None
    assert (held.direction, held.size, held.leverage) == (Direction.LONG, Decimal("0.002"), 2)


def test_an_order_the_market_refuses_is_rejected_as_by_the_real_exchange(database: Engine) -> None:
    simulated, account_id = opened_account(database)
    order = MarketOrder.opening("BTC", Direction.LONG, Decimal("0.00001"), SLIPPAGE)

    with pytest.raises(ExchangeRejectedOrderError) as rejected:
        simulated.place_market_order(access_of(account_id), order, btc_at(Decimal(90000)))
    assert "minimo" in rejected.value.exchange_message
    assert simulated.find_order(access_of(account_id), order) is None


def test_a_protection_waits_until_cancelled(database: Engine) -> None:
    simulated, account_id = opened_account(database)
    long_btc(simulated, account_id)
    stop = a_stop(Decimal(85000))

    order_id = simulated.place(access_of(account_id), stop)

    assert simulated.find(access_of(account_id), stop) == order_id
    assert [protection.order_id for protection in simulated.active(access_of(account_id), "BTC")] == [order_id]
    simulated.cancel(access_of(account_id), "BTC", order_id)
    assert simulated.active(access_of(account_id), "BTC") == ()
    with pytest.raises(ExchangeRejectedOrderError):
        simulated.cancel(access_of(account_id), "BTC", order_id)


def test_the_settlement_closes_at_the_stop_loss_on_the_real_price(database: Engine) -> None:
    simulated, account_id = opened_account(database)
    long_btc(simulated, account_id)
    simulated.place(access_of(account_id), a_stop(Decimal(85000)))

    assert simulated.open_coins() == frozenset({"BTC"})
    closed = simulated.settle({"BTC": btc_at(Decimal(84000))})

    executions = simulated.since(AccountReference.without_credentials(account_id.value), None).executions
    assert closed == 1
    assert simulated.position(access_of(account_id), "BTC") is None
    assert simulated.active(access_of(account_id), "BTC") == ()
    assert executions[-1].realized_pnl < 0
    assert not executions[-1].liquidation


def test_the_settlement_liquidates_beyond_the_liquidation_price(database: Engine) -> None:
    simulated, account_id = opened_account(database)
    long_btc(simulated, account_id)

    simulated.settle({"BTC": btc_at(Decimal(40000))})

    executions = simulated.since(AccountReference.without_credentials(account_id.value), None).executions
    assert simulated.position(access_of(account_id), "BTC") is None
    assert executions[-1].liquidation


def test_a_reset_closes_everything_and_starts_again_from_the_balance_given(database: Engine) -> None:
    simulated, account_id = opened_account(database)
    long_btc(simulated, account_id)
    simulated.place(access_of(account_id), a_stop(Decimal(85000)))

    simulated.reset(account_id, VirtualBalance(Decimal(500)))

    state = simulated.read_state(Credentials.without_fields(account_id))
    assert (state.balance.amount, state.positions) == (Decimal(500), ())
    assert simulated.active(access_of(account_id), "BTC") == ()
    assert simulated.open_coins() == frozenset()


def test_the_state_outlives_the_adapter_as_a_restart(database: Engine) -> None:
    tenant_id = new_tenant(database)
    account_id = AccountId.new()
    before = SqlAlchemySimulatedExchangeAdapter(database, tenant_id, EXECUTION, MARKET_ORDER_FEE_RATE)
    before.open(account_id, VirtualBalance(Decimal(1000)))
    long_btc(before, account_id)

    after = SqlAlchemySimulatedExchangeAdapter(database, tenant_id, EXECUTION, MARKET_ORDER_FEE_RATE)

    reading = after.cycle_reading(CycleAccess.without_credentials(account_id.value))
    activity = after.activity(AccountReference.without_credentials(account_id.value))
    [position] = reading.positions
    assert position.asset == "BTC"
    assert [held.asset for held in activity.positions] == ["BTC"]


def test_the_accounts_of_a_tenant_are_invisible_to_another(database: Engine) -> None:
    simulated, account_id = opened_account(database)
    long_btc(simulated, account_id)
    other = SqlAlchemySimulatedExchangeAdapter(database, new_tenant(database), EXECUTION, MARKET_ORDER_FEE_RATE)
    reference = AccountReference.without_credentials(account_id.value)

    assert other.open_coins() == frozenset()
    assert other.settle({"BTC": btc_at(Decimal(1))}) == 0
    with pytest.raises(ExchangeRejectedCredentialsError):
        other.read_state(Credentials.without_fields(account_id))
    with pytest.raises(ExchangeRejectedOrderError):
        other.position(access_of(account_id), "BTC")
    with pytest.raises(FlowCredentialsRefusedError):
        other.activity(reference)
    with pytest.raises(AccountNotFoundError):
        other.reset(account_id, VirtualBalance(Decimal(1)))
    assert other.since(reference, None).executions == ()
    assert simulated.position(access_of(account_id), "BTC") is not None


def test_the_history_since_an_instant_leaves_out_what_came_before(database: Engine) -> None:
    simulated, account_id = opened_account(database)
    long_btc(simulated, account_id)
    reference = AccountReference.without_credentials(account_id.value)
    [opening] = simulated.since(reference, None).executions

    later = simulated.since(reference, opening.executed_at + timedelta(seconds=1))

    assert (later.executions, later.movements, later.complete) == ((), (), True)


MAKER_FEE_RATE = Decimal("0.00015")
MINUTE = timedelta(minutes=1)
BOOK = MarketDepth(bids=(DepthLevel(Decimal(90000), Decimal(1)),), asks=(DepthLevel(Decimal(90010), Decimal(1)),))


def btc_with_book() -> Market:
    return replace(btc_at(Decimal(90005)), depth=BOOK, maker_fee_rate=MAKER_FEE_RATE)


def a_buy_at_limit(price: Decimal = Decimal(90000)) -> LimitOrder:
    return LimitOrder("BTC", Direction.LONG, Decimal("0.002"), price)


def a_waiting_buy(simulated: SqlAlchemySimulatedExchangeAdapter, account_id: AccountId) -> tuple[LimitOrder, datetime]:
    """A buy waiting at the best bid, with the instant the simulated exchange took it at."""
    order = a_buy_at_limit()
    simulated.place_limit_order(access_of(account_id), order, btc_with_book())
    return order, simulated.watched_since()["BTC"]


def traded_after(sent_at: datetime, low: Decimal, high: Decimal) -> TradedRange:
    """A whole minute of real trades after the instant, read up to its end."""
    starts_at = sent_at + MINUTE
    return TradedRange((TradedSpan(starts_at, low, high),), starts_at + MINUTE)


def available_margin(simulated: SqlAlchemySimulatedExchangeAdapter, account_id: AccountId) -> Decimal:
    return simulated.read_state(Credentials.without_fields(account_id)).available_margin.amount


def test_an_order_at_limit_waits_with_its_margin_committed(database: Engine) -> None:
    simulated, account_id = opened_account(database)

    order, sent_at = a_waiting_buy(simulated, account_id)

    assert simulated.limit_order_state(access_of(account_id), order) == LimitOrderState(None, resting=True)
    assert available_margin(simulated, account_id) == Decimal(1000) - Decimal(180)
    assert simulated.watched_since() == {"BTC": sent_at}
    assert simulated.position(access_of(account_id), "BTC") is None


def test_an_order_at_limit_that_would_cross_the_book_is_refused_as_by_the_real_exchange(database: Engine) -> None:
    simulated, account_id = opened_account(database)
    crossing = a_buy_at_limit(Decimal(90010))

    with pytest.raises(ExchangeRejectedOrderError) as rejected:
        simulated.place_limit_order(access_of(account_id), crossing, btc_with_book())

    assert Rejection.of(rejected.value.exchange_message).crossed_book
    assert simulated.limit_order_state(access_of(account_id), crossing) is None
    assert simulated.watched_since() == {}


def test_a_real_trade_below_the_price_executes_the_order_whole_at_its_price(database: Engine) -> None:
    simulated, account_id = opened_account(database)
    order, sent_at = a_waiting_buy(simulated, account_id)

    executed = simulated.execute_waiting({"BTC": traded_after(sent_at, Decimal(89990), Decimal(90005))})

    state = simulated.limit_order_state(access_of(account_id), order)
    held = simulated.position(access_of(account_id), "BTC")
    [fill] = simulated.since(AccountReference.without_credentials(account_id.value), None).executions
    assert executed == 1
    assert state is not None
    assert state.execution is not None
    assert not state.resting
    assert (state.execution.filled_size, state.execution.average_price) == (Decimal("0.002"), Decimal(90000))
    assert state.execution.fee == Decimal("0.002") * Decimal(90000) * MAKER_FEE_RATE
    assert held is not None
    assert (held.size, held.entry_price) == (Decimal("0.002"), Decimal(90000))
    assert (fill.order_id, fill.exchange_order_id) == (order.id.value, order.id.hex)
    assert simulated.watched_since() == {}


def test_a_real_trade_exactly_at_the_price_leaves_the_order_waiting_and_looked_at(database: Engine) -> None:
    simulated, account_id = opened_account(database)
    order, sent_at = a_waiting_buy(simulated, account_id)
    traded = traded_after(sent_at, Decimal(90000), Decimal(90005))

    executed = simulated.execute_waiting({"BTC": traded})

    assert executed == 0
    assert simulated.limit_order_state(access_of(account_id), order) == LimitOrderState(None, resting=True)
    assert simulated.watched_since() == {"BTC": traded.until}


def test_trades_not_given_for_the_asset_leave_the_instant_looked_at_where_it_was(database: Engine) -> None:
    simulated, account_id = opened_account(database)
    _, sent_at = a_waiting_buy(simulated, account_id)

    assert simulated.execute_waiting({}) == 0
    assert simulated.watched_since() == {"BTC": sent_at}


def test_a_cancelled_order_is_never_executed_and_frees_its_margin(database: Engine) -> None:
    simulated, account_id = opened_account(database)
    order, sent_at = a_waiting_buy(simulated, account_id)

    simulated.cancel_limit_order(access_of(account_id), order)
    simulated.cancel_limit_order(access_of(account_id), order)
    executed = simulated.execute_waiting({"BTC": traded_after(sent_at, Decimal(89000), Decimal(90005))})

    assert executed == 0
    assert simulated.limit_order_state(access_of(account_id), order) == LimitOrderState(None, resting=False)
    assert available_margin(simulated, account_id) == Decimal(1000)
    assert simulated.position(access_of(account_id), "BTC") is None


def test_an_order_that_only_reduces_is_cancelled_when_the_stop_loss_closes_its_position(database: Engine) -> None:
    simulated, account_id = opened_account(database)
    long_btc(simulated, account_id)
    simulated.place(access_of(account_id), a_stop(Decimal(85000)))
    closing = LimitOrder("BTC", Direction.LONG, Decimal("0.002"), Decimal(90010), reduce_only=True)
    simulated.place_limit_order(access_of(account_id), closing, btc_with_book())

    simulated.settle({"BTC": btc_at(Decimal(84000))})

    assert simulated.limit_order_state(access_of(account_id), closing) == LimitOrderState(None, resting=False)
    assert simulated.watched_since() == {}


def test_the_waiting_orders_outlive_the_adapter_as_a_restart(database: Engine) -> None:
    tenant_id = new_tenant(database)
    account_id = AccountId.new()
    before = SqlAlchemySimulatedExchangeAdapter(database, tenant_id, EXECUTION, MARKET_ORDER_FEE_RATE)
    before.open(account_id, VirtualBalance(Decimal(1000)))
    order, sent_at = a_waiting_buy(before, account_id)

    after = SqlAlchemySimulatedExchangeAdapter(database, tenant_id, EXECUTION, MARKET_ORDER_FEE_RATE)

    assert after.watched_since() == {"BTC": sent_at}
    assert after.execute_waiting({"BTC": traded_after(sent_at, Decimal(89990), Decimal(90005))}) == 1
    assert after.limit_order_state(access_of(account_id), order) is not None


def test_the_waiting_orders_of_a_tenant_are_invisible_to_another(database: Engine) -> None:
    simulated, account_id = opened_account(database)
    order, sent_at = a_waiting_buy(simulated, account_id)
    other = SqlAlchemySimulatedExchangeAdapter(database, new_tenant(database), EXECUTION, MARKET_ORDER_FEE_RATE)

    assert other.watched_since() == {}
    assert other.execute_waiting({"BTC": traded_after(sent_at, Decimal(89000), Decimal(90005))}) == 0
    assert simulated.limit_order_state(access_of(account_id), order) == LimitOrderState(None, resting=True)


def test_a_reset_leaves_no_order_waiting(database: Engine) -> None:
    simulated, account_id = opened_account(database)
    order, _ = a_waiting_buy(simulated, account_id)

    simulated.reset(account_id, VirtualBalance(Decimal(500)))

    assert simulated.limit_order_state(access_of(account_id), order) == LimitOrderState(None, resting=False)
    assert available_margin(simulated, account_id) == Decimal(500)


def test_the_table_of_the_orders_at_limit_is_of_the_tenant_under_row_level_security(database: Engine) -> None:
    """The migration: the table is there, forced under row level security, and a session without tenant sees no row."""
    simulated, account_id = opened_account(database)
    a_waiting_buy(simulated, account_id)

    with database.connect() as connection:
        security = connection.execute(
            text("SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname = 'simulated_limit_orders'")
        ).one()
        seen_without_tenant = connection.execute(text("SELECT count(*) FROM simulated_limit_orders")).scalar_one()

    assert "simulated_limit_orders" in inspect(database).get_table_names()
    assert tuple(security) == (True, True)
    assert seen_without_tenant == 0


HOUR = timedelta(hours=1)
RATE = Decimal("0.0001")
REAL_PRICE = {"BTC": btc_at(Decimal(100000))}


def a_long_of_tenant(database: Engine) -> tuple[SqlAlchemySimulatedExchangeAdapter, AccountId, TenantId]:
    tenant_id = new_tenant(database)
    simulated = SqlAlchemySimulatedExchangeAdapter(database, tenant_id, EXECUTION, MARKET_ORDER_FEE_RATE)
    account_id = AccountId.new()
    simulated.open(account_id, VirtualBalance(Decimal(1000)))
    long_btc(simulated, account_id)
    return simulated, account_id, tenant_id


def opened_at(simulated: SqlAlchemySimulatedExchangeAdapter, account_id: AccountId) -> datetime:
    [opening] = simulated.since(AccountReference.without_credentials(account_id.value), None).executions
    return opening.executed_at


def test_the_funding_of_a_position_is_due_from_its_opening_and_paid_once_per_hour(database: Engine) -> None:
    # R6.3.5, ADR funding-orario-del-conto-simulato-dai-tassi-reali.
    simulated, account_id, tenant_id = a_long_of_tenant(database)
    opening = opened_at(simulated, account_id)
    rates = {"BTC": (HourlyFundingRate(opening + HOUR, RATE), HourlyFundingRate(opening + 2 * HOUR, 2 * RATE))}
    credentials = Credentials.without_fields(account_id)
    before = simulated.read_state(credentials).balance.amount

    assert simulated.funding_due_since() == {"BTC": opening}
    assert simulated.settle_funding(rates, REAL_PRICE) == 2
    assert simulated.settle_funding(rates, REAL_PRICE) == 0

    # 0.002 BTC at 100000 is worth 200: a hundredth of 1% of it is 0.02, two hundredths 0.04.
    after = SqlAlchemySimulatedExchangeAdapter(database, tenant_id, EXECUTION, MARKET_ORDER_FEE_RATE)
    assert after.read_state(credentials).balance.amount == before - Decimal("0.06")
    assert after.funding_due_since() == {"BTC": opening + 2 * HOUR}
    window = after.since(AccountReference.without_credentials(account_id.value), opening)
    assert [(payment.asset, payment.amount, payment.paid_at) for payment in window.funding] == [
        ("BTC", Decimal("-0.02"), opening + HOUR),
        ("BTC", Decimal("-0.04"), opening + 2 * HOUR),
    ]


def test_a_payment_enters_the_history_from_the_instant_it_was_settled_at_not_from_its_hour(database: Engine) -> None:
    """A round that comes hours late settles hours older than the last reading of the ledger: the ledger still reads
    them, once each by asset and hour.
    """
    simulated, account_id, tenant_id = a_long_of_tenant(database)
    opening = opened_at(simulated, account_id)
    with database.begin() as connection:
        connection.execute(text("SELECT set_config('app.tenant_id', :tenant, true)"), {"tenant": str(tenant_id.value)})
        connection.execute(text("UPDATE simulated_positions SET funded_until = funded_until - interval '3 hours'"))
    late_hour = opening - HOUR

    simulated.settle_funding({"BTC": (HourlyFundingRate(late_hour, RATE),)}, REAL_PRICE)

    window = simulated.since(AccountReference.without_credentials(account_id.value), opening)
    assert [payment.paid_at for payment in window.funding] == [late_hour]


def test_the_funding_of_a_tenant_is_invisible_to_another_under_row_level_security(database: Engine) -> None:
    simulated, account_id, _ = a_long_of_tenant(database)
    opening = opened_at(simulated, account_id)
    rates = {"BTC": (HourlyFundingRate(opening + HOUR, RATE),)}
    simulated.settle_funding(rates, REAL_PRICE)
    other = SqlAlchemySimulatedExchangeAdapter(database, new_tenant(database), EXECUTION, MARKET_ORDER_FEE_RATE)

    with database.connect() as connection:
        security = connection.execute(
            text("SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname = 'simulated_funding'")
        ).one()
        seen_without_tenant = connection.execute(text("SELECT count(*) FROM simulated_funding")).scalar_one()

    assert other.funding_due_since() == {}
    assert other.settle_funding(rates, REAL_PRICE) == 0
    assert other.since(AccountReference.without_credentials(account_id.value), None).funding == ()
    assert tuple(security) == (True, True)
    assert seen_without_tenant == 0


def test_the_margin_in_common_of_an_asset_and_of_its_position_outlives_the_adapter(database: Engine) -> None:
    simulated, account_id = opened_account(database)
    access = access_of(account_id)
    order = MarketOrder.opening("BTC", Direction.LONG, Decimal("0.002"), SLIPPAGE)
    simulated.set_leverage(access, "BTC", 10, MarginMode.CROSS)
    simulated.place_market_order(access, order, btc_at(Decimal(90000)))

    simulated.settle({"BTC": btc_at(Decimal(60000))})

    [position] = simulated.read_state(Credentials.without_fields(account_id)).positions
    assert position.coin == "BTC"
    assert simulated.position(access, "BTC") is not None


def test_the_settlement_liquidates_the_positions_in_common_without_owing_anything(database: Engine) -> None:
    simulated, account_id = opened_account(database, Decimal(100))
    access = access_of(account_id)
    order = MarketOrder.opening("BTC", Direction.LONG, Decimal("0.01"), SLIPPAGE)
    simulated.set_leverage(access, "BTC", 10, MarginMode.CROSS)
    simulated.place_market_order(access, order, btc_at(Decimal(90000)))

    liquidated = simulated.settle({"BTC": btc_at(Decimal(70000))})

    state = simulated.read_state(Credentials.without_fields(account_id))
    window = simulated.since(AccountReference.without_credentials(account_id.value), None)
    assert liquidated == 1
    assert (state.positions, state.balance.amount) == ((), Decimal(0))
    assert window.executions[-1].liquidation


def test_the_protection_of_a_quota_closes_its_quantity_alone(database: Engine) -> None:
    # R1.1.10: on a shared asset each protection names the part of the position it closes.
    simulated, account_id = opened_account(database)
    long_btc(simulated, account_id)
    held = simulated.position(access_of(account_id), "BTC")
    assert held is not None
    half = held.size / 2
    simulated.place(access_of(account_id), replace(a_stop(Decimal(85000)), size=half))

    simulated.settle({"BTC": btc_at(Decimal(84000))})

    left = simulated.position(access_of(account_id), "BTC")
    assert left is not None
    assert left.size == half
