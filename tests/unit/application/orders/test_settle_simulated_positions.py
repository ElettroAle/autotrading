import logging
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from autotrading.application.orders.settle_simulated_positions import (
    SettleSimulatedPositionsCommand,
    SettleSimulatedPositionsUseCase,
)
from autotrading.domain.accounts.account_id import AccountId
from autotrading.domain.accounts.virtual_balance import VirtualBalance
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.market_depth import DepthLevel, MarketDepth
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.protection_kind import ProtectionKind
from autotrading.domain.orders.protection_order import ProtectionOrder
from autotrading.domain.orders.slippage import Slippage
from autotrading.domain.orders.trading_access import TradingAccess
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.funding_rate import FakeFundingRateAdapter
from tests.fakes.order_exchange import FakeOrderExchangeAdapter
from tests.fakes.simulated_exchange import SIMULATED, InMemorySimulatedExchangeAdapter, SimulatedExchangeStore
from tests.fakes.traded_range import FakeTradedRangeAdapter

MINUTE = timedelta(minutes=1)
# The orders at limit are sent inside a minute; the round of NOW runs once the minute after it is over.
SENT_AT = datetime(2026, 12, 11, 12, 0, 20, tzinfo=UTC)
NEXT_MINUTE = datetime(2026, 12, 11, 12, 1, tzinfo=UTC)
NOW = NEXT_MINUTE + MINUTE + timedelta(seconds=5)


class Tenants:
    def __init__(self, *tenant_ids: TenantId) -> None:
        self.ids = tenant_ids

    def tenant_ids(self) -> tuple[TenantId, ...]:
        return self.ids


def a_long_with_stop(
    store: SimulatedExchangeStore, market: FakeOrderExchangeAdapter, tenant_id: TenantId, coin: str = "BTC"
) -> AccountId:
    adapter = InMemorySimulatedExchangeAdapter(store, tenant_id)
    account_id = AccountId.new()
    adapter.open(account_id, VirtualBalance(Decimal(1000)))
    access = TradingAccess.without_credentials(SIMULATED, account_id.value)
    size = Decimal("0.002") if coin == "BTC" else Decimal("0.05")
    order = MarketOrder.opening(coin, Direction.LONG, size, Slippage.default())
    adapter.place_market_order(access, order, market.markets[coin])
    stop = market.markets[coin].mid_price * Decimal("0.98")
    adapter.place(access, ProtectionOrder(coin, ProtectionKind.STOP_LOSS, Direction.LONG, stop))
    return account_id


def use_case(
    store: SimulatedExchangeStore,
    market: FakeOrderExchangeAdapter,
    *tenants: TenantId,
    trades: FakeTradedRangeAdapter | None = None,
    funding: FakeFundingRateAdapter | None = None,
) -> SettleSimulatedPositionsUseCase:
    return SettleSimulatedPositionsUseCase(
        market,
        trades or FakeTradedRangeAdapter(),
        funding or FakeFundingRateAdapter(),
        Tenants(*tenants),
        lambda tenant_id: InMemorySimulatedExchangeAdapter(store, tenant_id),
    )


def test_closes_the_positions_of_every_tenant_whose_stop_the_real_price_reached() -> None:
    store, market = SimulatedExchangeStore(), FakeOrderExchangeAdapter()
    anna, bruno = TenantId.new(), TenantId.new()
    accounts = [a_long_with_stop(store, market, anna), a_long_with_stop(store, market, bruno)]
    market.markets["BTC"] = replace(market.markets["BTC"], mid_price=Decimal(97000))

    settled = use_case(store, market, anna, bruno).execute(SettleSimulatedPositionsCommand(NOW))

    assert settled == 2
    assert [store.books[account.value][1].account.positions for account in accounts] == [(), ()]


def test_reads_the_market_of_each_asset_once_per_round() -> None:
    store, market = SimulatedExchangeStore(), FakeOrderExchangeAdapter()
    anna, bruno = TenantId.new(), TenantId.new()
    a_long_with_stop(store, market, anna)
    a_long_with_stop(store, market, bruno)
    market.market_readings.clear()

    use_case(store, market, anna, bruno).execute(SettleSimulatedPositionsCommand(NOW))

    assert market.market_readings == ["BTC"]
    assert market.order_market_readings == []


def test_a_tenant_without_simulated_positions_reads_no_market() -> None:
    store, market = SimulatedExchangeStore(), FakeOrderExchangeAdapter()

    settled = use_case(store, market, TenantId.new()).execute(SettleSimulatedPositionsCommand(NOW))

    assert (settled, market.market_readings) == (0, [])


def test_an_asset_the_real_market_no_longer_trades_is_left_as_it_is() -> None:
    store, market = SimulatedExchangeStore(), FakeOrderExchangeAdapter()
    anna = TenantId.new()
    btc = a_long_with_stop(store, market, anna)
    eth = a_long_with_stop(store, market, anna, "ETH")
    market.markets["ETH"] = replace(market.markets["ETH"], mid_price=Decimal(3000))
    del market.markets["BTC"]

    settled = use_case(store, market, anna).execute(SettleSimulatedPositionsCommand(NOW))

    assert settled == 1
    assert [position.coin for position in store.books[btc.value][1].account.positions] == ["BTC"]
    assert store.books[eth.value][1].account.positions == ()


def a_waiting_buy(
    store: SimulatedExchangeStore,
    market: FakeOrderExchangeAdapter,
    tenant_id: TenantId,
    coin: str = "BTC",
    sent_at: datetime = SENT_AT,
) -> tuple[AccountId, LimitOrder]:
    """An account of the tenant with a buy waiting at the best bid of the asset, a tenth below its price."""
    store.now = sent_at
    adapter = InMemorySimulatedExchangeAdapter(store, tenant_id)
    account_id = AccountId.new()
    adapter.open(account_id, VirtualBalance(Decimal(1000)))
    price = market.markets[coin].mid_price * Decimal("0.9999")
    depth = MarketDepth(bids=(DepthLevel(price, Decimal(1)),), asks=())
    order = LimitOrder(coin, Direction.LONG, Decimal("0.01"), price)
    access = TradingAccess.without_credentials(SIMULATED, account_id.value)
    adapter.place_limit_order(access, order, replace(market.markets[coin], depth=depth))
    return account_id, order


def waiting_ids(store: SimulatedExchangeStore, account_id: AccountId) -> list[object]:
    return [waiting.id for waiting in store.books[account_id.value][1].orders]


def test_executes_the_waiting_orders_of_every_tenant_a_real_trade_went_beyond() -> None:
    store, market, trades = SimulatedExchangeStore(), FakeOrderExchangeAdapter(), FakeTradedRangeAdapter()
    anna, bruno = TenantId.new(), TenantId.new()
    (first, order), (second, _) = a_waiting_buy(store, market, anna), a_waiting_buy(store, market, bruno)
    trades.trade("BTC", NEXT_MINUTE, order.price - 1)
    store.now = NOW

    use_case(store, market, anna, bruno, trades=trades).execute(SettleSimulatedPositionsCommand(NOW))

    assert [waiting_ids(store, account) for account in (first, second)] == [[], []]
    assert [fill.fill.price for fill in store.fills] == [order.price, order.price]


def test_reads_the_real_trades_of_each_asset_once_per_round_from_the_oldest_instant_looked_at() -> None:
    store, market, trades = SimulatedExchangeStore(), FakeOrderExchangeAdapter(), FakeTradedRangeAdapter()
    anna, bruno = TenantId.new(), TenantId.new()
    a_waiting_buy(store, market, anna, sent_at=SENT_AT + MINUTE)
    a_waiting_buy(store, market, bruno)
    a_waiting_buy(store, market, bruno, "ETH", SENT_AT + 2 * MINUTE)

    use_case(store, market, anna, bruno, trades=trades).execute(SettleSimulatedPositionsCommand(NOW))

    assert trades.readings == [("BTC", SENT_AT), ("ETH", SENT_AT + 2 * MINUTE)]


def test_without_waiting_orders_no_real_trade_is_read() -> None:
    store, market, trades = SimulatedExchangeStore(), FakeOrderExchangeAdapter(), FakeTradedRangeAdapter()
    anna = TenantId.new()
    a_long_with_stop(store, market, anna)

    use_case(store, market, anna, trades=trades).execute(SettleSimulatedPositionsCommand(NOW))

    assert trades.readings == []


def test_an_order_executed_opens_a_position_the_same_round_shows_at_the_real_price() -> None:
    store, market, trades = SimulatedExchangeStore(), FakeOrderExchangeAdapter(), FakeTradedRangeAdapter()
    anna = TenantId.new()
    account, order = a_waiting_buy(store, market, anna)
    trades.trade("BTC", NEXT_MINUTE, order.price - 1)

    settled = use_case(store, market, anna, trades=trades).execute(SettleSimulatedPositionsCommand(NOW))

    [position] = store.books[account.value][1].account.positions
    assert settled == 0
    assert position.entry_price == order.price
    assert position.mark == market.markets["BTC"].mid_price
    assert market.order_market_readings == []


@pytest.mark.parametrize("failure", ["unreadable", "unlisted"])
def test_trades_that_cannot_be_read_leave_the_orders_of_the_asset_waiting_and_settle_everything_else(
    failure: str, caplog: pytest.LogCaptureFixture
) -> None:
    store, market, trades = SimulatedExchangeStore(), FakeOrderExchangeAdapter(), FakeTradedRangeAdapter()
    anna = TenantId.new()
    btc, btc_order = a_waiting_buy(store, market, anna)
    eth, eth_order = a_waiting_buy(store, market, anna, "ETH")
    stopped = a_long_with_stop(store, market, anna)
    trades.trade("BTC", NEXT_MINUTE, btc_order.price - 1)
    trades.trade("ETH", NEXT_MINUTE, eth_order.price - 1)
    getattr(trades, failure).add("BTC")
    market.markets["BTC"] = replace(market.markets["BTC"], mid_price=Decimal(97000))

    with caplog.at_level(logging.WARNING, logger="autotrading.orders"):
        settled = use_case(store, market, anna, trades=trades).execute(SettleSimulatedPositionsCommand(NOW))

    [waiting] = store.books[btc.value][1].orders
    assert (waiting.id, waiting.watched_until) == (btc_order.id, SENT_AT)
    assert waiting_ids(store, eth) == []
    assert settled == 1
    assert store.books[stopped.value][1].account.positions == ()
    assert [(record.message, record.__dict__["asset"]) for record in caplog.records] == [
        ("scambi reali non letti", "BTC")
    ]


def test_the_round_after_a_failed_reading_reads_again_from_the_same_instant() -> None:
    store, market, trades = SimulatedExchangeStore(), FakeOrderExchangeAdapter(), FakeTradedRangeAdapter()
    anna = TenantId.new()
    account, order = a_waiting_buy(store, market, anna)
    trades.trade("BTC", NEXT_MINUTE, order.price - 1)
    trades.unreadable.add("BTC")
    settle = use_case(store, market, anna, trades=trades)
    settle.execute(SettleSimulatedPositionsCommand(NOW))
    trades.unreadable.clear()

    settle.execute(SettleSimulatedPositionsCommand(NOW + MINUTE))

    assert trades.readings == [("BTC", SENT_AT), ("BTC", SENT_AT)]
    assert waiting_ids(store, account) == []


def test_an_order_no_trade_went_beyond_is_read_next_from_where_the_reading_was_complete() -> None:
    store, market, trades = SimulatedExchangeStore(), FakeOrderExchangeAdapter(), FakeTradedRangeAdapter()
    anna = TenantId.new()
    account, order = a_waiting_buy(store, market, anna)
    trades.trade("BTC", NEXT_MINUTE, order.price)
    settle = use_case(store, market, anna, trades=trades)

    settle.execute(SettleSimulatedPositionsCommand(NOW))
    settle.execute(SettleSimulatedPositionsCommand(NOW + MINUTE))

    assert trades.readings == [("BTC", SENT_AT), ("BTC", NEXT_MINUTE + MINUTE)]
    assert waiting_ids(store, account) == [order.id]


def test_the_orders_executed_are_told_in_the_log_of_the_operations(caplog: pytest.LogCaptureFixture) -> None:
    store, market, trades = SimulatedExchangeStore(), FakeOrderExchangeAdapter(), FakeTradedRangeAdapter()
    anna = TenantId.new()
    _, order = a_waiting_buy(store, market, anna)
    trades.trade("BTC", NEXT_MINUTE, order.price - 1)

    with caplog.at_level(logging.INFO, logger="autotrading.orders"):
        use_case(store, market, anna, trades=trades).execute(SettleSimulatedPositionsCommand(NOW))

    assert [(record.message, record.__dict__["orders"]) for record in caplog.records] == [
        ("ordini a limite simulati eseguiti sugli scambi reali", 1)
    ]


# R6.3.5, ADR funding-orario-del-conto-simulato-dai-tassi-reali: the positions open at twenty past ten pay the
# funding of the hours that turn after it.
OPENED_AT = datetime(2026, 12, 13, 10, 20, tzinfo=UTC)
ELEVEN, NOON = datetime(2026, 12, 13, 11, tzinfo=UTC), datetime(2026, 12, 13, 12, tzinfo=UTC)
RATE = Decimal("0.0001")


def a_long_opened_at(
    store: SimulatedExchangeStore, market: FakeOrderExchangeAdapter, tenant_id: TenantId, opened_at: datetime
) -> AccountId:
    store.now = opened_at
    return a_long_with_stop(store, market, tenant_id)


def funding_of(store: SimulatedExchangeStore, account_id: AccountId) -> list[tuple[Decimal, datetime]]:
    return [
        (each.payment.amount, each.payment.paid_at) for each in store.funding if each.account_id == account_id.value
    ]


def test_pays_the_funding_of_every_tenant_on_the_rates_read_once_per_asset_from_the_oldest_hour_due() -> None:
    store, market, funding = SimulatedExchangeStore(), FakeOrderExchangeAdapter(), FakeFundingRateAdapter()
    anna, bruno = TenantId.new(), TenantId.new()
    early = a_long_opened_at(store, market, anna, OPENED_AT)
    late = a_long_opened_at(store, market, bruno, OPENED_AT + timedelta(hours=1))
    funding.publish("BTC", ELEVEN, RATE)
    funding.publish("BTC", NOON, 2 * RATE)
    now = NOON + MINUTE
    store.now = now

    use_case(store, market, anna, bruno, funding=funding).execute(SettleSimulatedPositionsCommand(now))

    # 0.002 BTC at 100000 is 200 USDC: a hundredth of 1% of it is 0.02.
    assert funding.readings == [("BTC", OPENED_AT, now)]
    assert funding_of(store, early) == [(Decimal("-0.02"), ELEVEN), (Decimal("-0.04"), NOON)]
    assert funding_of(store, late) == [(Decimal("-0.04"), NOON)]


def test_no_rate_is_read_before_an_hour_turned_after_the_last_one_settled() -> None:
    store, market, funding = SimulatedExchangeStore(), FakeOrderExchangeAdapter(), FakeFundingRateAdapter()
    anna = TenantId.new()
    a_long_opened_at(store, market, anna, OPENED_AT)
    settle = use_case(store, market, anna, funding=funding)

    settle.execute(SettleSimulatedPositionsCommand(ELEVEN - MINUTE))
    funding.publish("BTC", ELEVEN, RATE)
    settle.execute(SettleSimulatedPositionsCommand(ELEVEN + MINUTE))
    settle.execute(SettleSimulatedPositionsCommand(ELEVEN + 2 * MINUTE))

    assert funding.readings == [("BTC", OPENED_AT, ELEVEN + MINUTE)]


def test_without_simulated_positions_no_rate_is_read() -> None:
    store, market, funding = SimulatedExchangeStore(), FakeOrderExchangeAdapter(), FakeFundingRateAdapter()

    use_case(store, market, TenantId.new(), funding=funding).execute(SettleSimulatedPositionsCommand(NOON))

    assert funding.readings == []


def test_the_funding_is_paid_at_the_price_of_the_market_the_round_reads_once_for_the_positions_too() -> None:
    store, market, funding = SimulatedExchangeStore(), FakeOrderExchangeAdapter(), FakeFundingRateAdapter()
    anna = TenantId.new()
    account = a_long_opened_at(store, market, anna, OPENED_AT)
    funding.publish("BTC", ELEVEN, RATE)
    market.markets["BTC"] = replace(market.markets["BTC"], mid_price=Decimal(99000))
    market.market_readings.clear()

    use_case(store, market, anna, funding=funding).execute(SettleSimulatedPositionsCommand(ELEVEN + MINUTE))

    assert funding_of(store, account) == [(Decimal("-0.0198"), ELEVEN)]
    assert market.market_readings == ["BTC"]
    [position] = store.books[account.value][1].account.positions
    assert position.mark == Decimal(99000)


@pytest.mark.parametrize("failure", ["unreadable", "unlisted"])
def test_rates_that_cannot_be_read_leave_the_hours_due_for_the_next_round_and_settle_everything_else(
    failure: str, caplog: pytest.LogCaptureFixture
) -> None:
    store, market, funding = SimulatedExchangeStore(), FakeOrderExchangeAdapter(), FakeFundingRateAdapter()
    anna = TenantId.new()
    btc = a_long_opened_at(store, market, anna, OPENED_AT)
    eth = a_long_with_stop(store, market, anna, "ETH")
    funding.publish("BTC", ELEVEN, RATE)
    funding.publish("ETH", ELEVEN, RATE)
    getattr(funding, failure).add("BTC")
    market.markets["BTC"] = replace(market.markets["BTC"], mid_price=Decimal(97000))
    settle = use_case(store, market, anna, funding=funding)

    with caplog.at_level(logging.WARNING, logger="autotrading.orders"):
        settled = settle.execute(SettleSimulatedPositionsCommand(ELEVEN + MINUTE))
    getattr(funding, failure).clear()
    settle.execute(SettleSimulatedPositionsCommand(ELEVEN + 2 * MINUTE))

    assert settled == 1
    assert store.books[btc.value][1].account.positions == ()
    assert funding_of(store, btc) == []
    assert funding_of(store, eth) == [(Decimal("-0.02"), ELEVEN)]
    assert [(record.message, record.__dict__["asset"]) for record in caplog.records] == [
        ("tassi di funding reali non letti", "BTC")
    ]


def test_the_round_after_a_failed_reading_reads_the_rates_again_from_the_same_hour() -> None:
    store, market, funding = SimulatedExchangeStore(), FakeOrderExchangeAdapter(), FakeFundingRateAdapter()
    anna = TenantId.new()
    account = a_long_opened_at(store, market, anna, OPENED_AT)
    funding.publish("BTC", ELEVEN, RATE)
    funding.unreadable.add("BTC")
    settle = use_case(store, market, anna, funding=funding)
    settle.execute(SettleSimulatedPositionsCommand(ELEVEN + MINUTE))
    funding.unreadable.clear()
    funding.publish("BTC", NOON, RATE)

    settle.execute(SettleSimulatedPositionsCommand(NOON + MINUTE))

    assert [since for _, since, _ in funding.readings] == [OPENED_AT, OPENED_AT]
    assert [paid_at for _, paid_at in funding_of(store, account)] == [ELEVEN, NOON]


def test_an_asset_the_real_market_no_longer_trades_keeps_its_hours_due() -> None:
    store, market, funding = SimulatedExchangeStore(), FakeOrderExchangeAdapter(), FakeFundingRateAdapter()
    anna = TenantId.new()
    account = a_long_opened_at(store, market, anna, OPENED_AT)
    funding.publish("BTC", ELEVEN, RATE)
    del market.markets["BTC"]

    use_case(store, market, anna, funding=funding).execute(SettleSimulatedPositionsCommand(ELEVEN + MINUTE))

    assert funding_of(store, account) == []
    assert store.books[account.value][1].funding_due_since() == {"BTC": OPENED_AT}


def test_the_funding_paid_is_told_in_the_log_of_the_operations(caplog: pytest.LogCaptureFixture) -> None:
    store, market, funding = SimulatedExchangeStore(), FakeOrderExchangeAdapter(), FakeFundingRateAdapter()
    anna = TenantId.new()
    a_long_opened_at(store, market, anna, OPENED_AT)
    funding.publish("BTC", ELEVEN, RATE)
    funding.publish("BTC", NOON, RATE)

    with caplog.at_level(logging.INFO, logger="autotrading.orders"):
        use_case(store, market, anna, funding=funding).execute(SettleSimulatedPositionsCommand(NOON + MINUTE))

    assert [(record.message, record.__dict__["payments"]) for record in caplog.records] == [
        ("funding simulato regolato sui tassi reali", 2)
    ]
