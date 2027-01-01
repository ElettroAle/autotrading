from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from autotrading.domain.margin_mode import MarginMode
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.errors import (
    InsufficientMarginError,
    LimitOrderWouldCrossBookError,
    UnknownSimulatedProtectionError,
)
from autotrading.domain.orders.funding_rate import HourlyFundingRate
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.market_depth import DepthLevel, MarketDepth
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.protection_kind import ProtectionKind
from autotrading.domain.orders.protection_order import ProtectionOrder
from autotrading.domain.orders.simulation.simulated_account import SimulatedAccount
from autotrading.domain.orders.simulation.simulated_book import Settlement, SimulatedBook, SimulatedProtection
from autotrading.domain.orders.simulation.simulated_execution import SimulatedExecution
from autotrading.domain.orders.simulation.simulated_funding import SimulatedFunding
from autotrading.domain.orders.simulation.simulated_limit_order import SimulatedLimitOrder
from autotrading.domain.orders.simulation.simulated_position import SimulatedPosition
from autotrading.domain.orders.slippage import Slippage
from autotrading.domain.orders.traded_range import TradedRange, TradedSpan

AT = datetime(2026, 11, 22, 12, tzinfo=UTC)
ENGINE = SimulatedExecution(Slippage(Decimal("0.001")))
STOP = ProtectionOrder("BTC", ProtectionKind.STOP_LOSS, Direction.LONG, Decimal(88000))
TARGET = ProtectionOrder("BTC", ProtectionKind.TAKE_PROFIT, Direction.LONG, Decimal(95000))


def a_market(price: Decimal = Decimal(90000), coin: str = "BTC") -> Market:
    return Market(coin, 40, 5, price, Decimal(10), taker_fee_rate=Decimal("0.00045"))


def a_long(leverage: int = 2, coin: str = "BTC") -> SimulatedPosition:
    margin = Decimal("0.01") * Decimal(90000) / leverage
    return SimulatedPosition(
        coin, Direction.LONG, Decimal("0.01"), leverage, Decimal(90000), margin, Decimal("0.0125"), funded_until=AT
    )


def a_book(*positions: SimulatedPosition, protections: tuple[SimulatedProtection, ...] = ()) -> SimulatedBook:
    return SimulatedBook(SimulatedAccount(Decimal(1000), positions), protections=protections)


def test_the_leverage_of_an_asset_is_one_until_it_is_set() -> None:
    book = a_book()

    assert book.leverage_of("BTC") == 1
    assert book.with_leverage("BTC", 3).leverage_of("BTC") == 3


def test_the_leverage_of_an_asset_without_one_set_is_the_one_of_its_position() -> None:
    assert a_book(a_long(leverage=5)).leverage_of("BTC") == 5


def test_an_order_executes_with_the_leverage_set_and_marks_the_position() -> None:
    order = MarketOrder("BTC", Direction.LONG, Decimal("0.001"), Slippage.default())

    book, fill = a_book().with_leverage("BTC", 4).executed(ENGINE, a_market(), order, AT)

    position = book.account.position_of("BTC")
    assert position is not None
    assert position.leverage == 4
    assert position.mark == Decimal(90000)
    assert fill.size == Decimal("0.001")


def test_a_protection_waits_until_it_is_removed() -> None:
    book = a_book(a_long()).with_protection(SimulatedProtection("1", STOP))

    assert [protection.order_id for protection in book.active("BTC")] == ["1"]
    assert book.active("ETH") == ()
    assert book.without_protection("1").active("BTC") == ()


def test_a_protection_not_waiting_cannot_be_removed() -> None:
    with pytest.raises(UnknownSimulatedProtectionError):
        a_book().without_protection("1")


def test_the_settlement_closes_a_position_whose_stop_loss_the_price_reached() -> None:
    book = a_book(a_long(), protections=(SimulatedProtection("1", STOP), SimulatedProtection("2", TARGET)))

    settlement = book.settled(ENGINE, {"BTC": a_market(Decimal(88000))}, AT)

    assert settlement.book.account.position_of("BTC") is None
    assert settlement.book.protections == ()
    (settled,) = settlement.fills
    assert settled.client_order_id == STOP.client_order_id
    assert settled.fill.realized_pnl < 0
    assert settlement.book.account.balance == Decimal(1000) + settled.fill.realized_pnl - settled.fill.fee


def test_the_settlement_liquidates_a_position_beyond_its_liquidation_price() -> None:
    position = a_long(leverage=10)
    book = a_book(position, protections=(SimulatedProtection("1", STOP),))

    settlement = book.settled(ENGINE, {"BTC": a_market(position.liquidation_price - 1)}, AT)

    (settled,) = settlement.fills
    assert settled.fill.liquidation
    assert settled.client_order_id is None
    assert settlement.book.account.position_of("BTC") is None
    assert settlement.book.protections == ()


def test_the_settlement_marks_a_position_no_price_closes() -> None:
    settlement = a_book(a_long()).settled(ENGINE, {"BTC": a_market(Decimal(91000))}, AT)

    position = settlement.book.account.position_of("BTC")
    assert position is not None
    assert position.mark == Decimal(91000)
    assert settlement.book.account.value == Decimal(1010)
    assert settlement.fills == ()


def test_the_settlement_leaves_a_position_without_a_market_as_it_is() -> None:
    book = a_book(a_long())

    assert book.settled(ENGINE, {}, AT).book == book


def test_a_reset_closes_every_position_at_its_last_price_and_brings_the_balance() -> None:
    marked = replace(a_long(), mark_price=Decimal(89000))
    book = a_book(marked, protections=(SimulatedProtection("1", STOP),)).with_leverage("BTC", 3)

    reset = book.reset(Decimal(500), AT)

    (fill,) = reset.fills
    assert fill.price == Decimal(89000)
    assert fill.realized_pnl == Decimal(-10)
    assert fill.fee == 0
    assert not fill.is_buy
    assert reset.movement == Decimal(500) - (Decimal(1000) - Decimal(10))
    assert reset.book == SimulatedBook(SimulatedAccount(Decimal(500)))


def test_a_reset_of_a_short_buys_it_back() -> None:
    short = SimulatedPosition(
        "BTC", Direction.SHORT, Decimal("0.01"), 2, Decimal(90000), Decimal(450), Decimal("0.01"), funded_until=AT
    )

    (fill,) = a_book(short).reset(Decimal(1000), AT).fills

    assert fill.is_buy
    assert fill.start_position == Decimal("-0.01")


MINUTE = timedelta(minutes=1)
NEXT_MINUTE = AT + MINUTE
MAKER_FEE_RATE = Decimal("0.00015")
BOOK = MarketDepth(bids=(DepthLevel(Decimal(90000), Decimal(1)),), asks=(DepthLevel(Decimal(90010), Decimal(1)),))


def a_book_market(coin: str = "BTC") -> Market:
    return replace(a_market(Decimal(90005), coin), depth=BOOK, maker_fee_rate=MAKER_FEE_RATE)


def a_buy(price: str = "90000", coin: str = "BTC", size: str = "0.002") -> LimitOrder:
    return LimitOrder(coin, Direction.LONG, Decimal(size), Decimal(price))


def a_closing(price: str = "90010") -> LimitOrder:
    return LimitOrder("BTC", Direction.LONG, Decimal("0.01"), Decimal(price), reduce_only=True)


def traded(low: str, high: str, starts_at: datetime = NEXT_MINUTE) -> TradedRange:
    return TradedRange((TradedSpan(starts_at, Decimal(low), Decimal(high)),), starts_at + MINUTE)


def test_an_order_at_limit_waits_with_the_leverage_set_and_commits_its_margin() -> None:
    order = a_buy()

    book = a_book().with_leverage("BTC", 2).with_limit_order(ENGINE, a_book_market(), order, AT)

    [waiting] = book.orders
    assert (waiting.order, waiting.leverage, waiting.placed_at, waiting.watched_until) == (order, 2, AT, AT)
    assert book.account.available_margin == Decimal(1000) - Decimal(90)
    assert book.account.positions == ()


def test_an_order_at_limit_the_engine_refuses_never_waits() -> None:
    with pytest.raises(LimitOrderWouldCrossBookError):
        a_book().with_limit_order(ENGINE, a_book_market(), a_buy("90010"), AT)


def test_the_margin_of_a_second_order_counts_the_one_the_first_commits() -> None:
    first = SimulatedBook(SimulatedAccount(Decimal(200))).with_limit_order(ENGINE, a_book_market(), a_buy(), AT)

    with pytest.raises(InsufficientMarginError):
        first.with_limit_order(ENGINE, a_book_market(), a_buy(), AT)


def test_a_cancelled_order_waits_no_more_and_frees_its_margin() -> None:
    order = a_buy()
    book = a_book().with_limit_order(ENGINE, a_book_market(), order, AT)

    cancelled = book.without_limit_order(order.id)

    assert cancelled.orders == ()
    assert cancelled.account.available_margin == Decimal(1000)
    assert cancelled.without_limit_order(order.id) == cancelled


def test_each_asset_with_waiting_orders_is_watched_since_the_oldest_instant_already_looked_at() -> None:
    book = (
        a_book()
        .with_limit_order(ENGINE, a_book_market(), a_buy(), AT)
        .with_limit_order(ENGINE, a_book_market(), a_buy("89990"), AT + MINUTE)
        .with_limit_order(ENGINE, a_book_market("ETH"), a_buy(coin="ETH"), AT + 2 * MINUTE)
    )

    assert book.watched_since() == {"BTC": AT, "ETH": AT + 2 * MINUTE}
    assert a_book().watched_since() == {}


def test_a_real_trade_below_the_price_executes_a_buy_whole_at_its_price() -> None:
    order = a_buy()
    book = a_book().with_leverage("BTC", 2).with_limit_order(ENGINE, a_book_market(), order, AT)

    settlement = book.traded(ENGINE, {"BTC": traded("89990", "90005")}, NEXT_MINUTE + MINUTE)

    [settled] = settlement.fills
    position = settlement.book.account.position_of("BTC")
    assert (settled.client_order_id, settled.fill.size, settled.fill.price) == (order.id, order.size, order.price)
    assert settled.fill.fee == order.value * MAKER_FEE_RATE
    assert settled.fill.executed_at == NEXT_MINUTE + MINUTE
    assert settlement.book.orders == ()
    assert position is not None
    assert position.margin == Decimal(90)
    assert settlement.book.account.available_margin == Decimal(1000) - Decimal(90) - settled.fill.fee


def test_a_real_trade_exactly_at_the_price_leaves_the_order_waiting_and_looked_at() -> None:
    book = a_book().with_limit_order(ENGINE, a_book_market(), a_buy(), AT)

    settlement = book.traded(ENGINE, {"BTC": traded("90000", "90005")}, NEXT_MINUTE + MINUTE)

    [waiting] = settlement.book.orders
    assert settlement.fills == ()
    assert waiting.watched_until == NEXT_MINUTE + MINUTE
    assert settlement.book.account.available_margin == Decimal(1000) - Decimal(180)


def test_an_order_whose_asset_has_no_reading_stays_as_it_is() -> None:
    book = a_book().with_limit_order(ENGINE, a_book_market(), a_buy(), AT)

    settlement = book.traded(ENGINE, {"ETH": traded("1", "2")}, NEXT_MINUTE + MINUTE)

    assert settlement == Settlement(book, ())


def test_each_order_counts_only_the_trades_after_its_own_sending() -> None:
    older, newer = a_buy(), a_buy("89995")
    book = (
        a_book()
        .with_limit_order(ENGINE, a_book_market(), older, AT)
        .with_limit_order(ENGINE, a_book_market(), newer, NEXT_MINUTE + timedelta(seconds=30))
    )

    settlement = book.traded(ENGINE, {"BTC": traded("89000", "90005")}, NEXT_MINUTE + MINUTE)

    assert [settled.client_order_id for settled in settlement.fills] == [older.id]
    assert [waiting.id for waiting in settlement.book.orders] == [newer.id]


def test_a_closing_at_limit_executed_closes_the_position_and_leaves_its_protections_to_who_placed_them() -> None:
    closing = a_closing()
    book = a_book(a_long(), protections=(SimulatedProtection("1", STOP),)).with_limit_order(
        ENGINE, a_book_market(), closing, AT
    )

    settlement = book.traded(ENGINE, {"BTC": traded("90000", "90020")}, NEXT_MINUTE + MINUTE)

    [settled] = settlement.fills
    assert settlement.book.account.positions == ()
    assert settled.fill.realized_pnl == Decimal("0.01") * 10
    assert [protection.order_id for protection in settlement.book.protections] == ["1"]


def test_a_closing_at_limit_cancels_itself_when_a_protection_closes_its_position() -> None:
    book = a_book(a_long(), protections=(SimulatedProtection("1", STOP),)).with_limit_order(
        ENGINE, a_book_market(), a_closing(), AT
    )

    settlement = book.settled(ENGINE, {"BTC": a_market(Decimal(88000))}, AT)

    assert settlement.book.account.positions == ()
    assert settlement.book.orders == ()


def test_a_closing_at_limit_cancels_itself_when_an_order_at_the_market_closes_its_position() -> None:
    book = a_book(a_long()).with_limit_order(ENGINE, a_book_market(), a_closing(), AT)
    closing = MarketOrder("BTC", Direction.LONG, Decimal("0.01"), Slippage.default(), reduce_only=True)

    closed, _ = book.executed(ENGINE, a_market(), closing, AT)

    assert closed.orders == ()


def test_a_closing_at_limit_keeps_waiting_while_its_position_is_only_reduced() -> None:
    book = a_book(a_long()).with_limit_order(ENGINE, a_book_market(), a_closing(), AT)
    reducing = MarketOrder("BTC", Direction.LONG, Decimal("0.004"), Slippage.default(), reduce_only=True)

    reduced, _ = book.executed(ENGINE, a_market(), reducing, AT)

    assert [waiting.order.reduce_only for waiting in reduced.orders] == [True]


def test_a_second_closing_at_limit_cancels_itself_when_the_first_closes_the_position() -> None:
    first, second = a_closing(), a_closing("90020")
    book = (
        a_book(a_long())
        .with_limit_order(ENGINE, a_book_market(), first, AT)
        .with_limit_order(ENGINE, a_book_market(), second, AT)
    )

    settlement = book.traded(ENGINE, {"BTC": traded("90000", "90030")}, NEXT_MINUTE + MINUTE)

    assert [settled.client_order_id for settled in settlement.fills] == [first.id]
    assert settlement.book.orders == ()


def test_a_reset_leaves_no_order_waiting() -> None:
    book = a_book().with_limit_order(ENGINE, a_book_market(), a_buy(), AT)

    assert book.reset(Decimal(500), AT).book.orders == ()
    assert book.reset(Decimal(500), AT).book.account.available_margin == Decimal(500)


HOUR = timedelta(hours=1)
RATE = Decimal("0.0001")


def a_short(coin: str = "ETH") -> SimulatedPosition:
    return SimulatedPosition(
        coin, Direction.SHORT, Decimal(1), 2, Decimal(3000), Decimal(1500), Decimal("0.0125"), funded_until=AT
    )


def test_the_funding_of_each_asset_is_due_from_the_last_hour_its_position_settled() -> None:
    # R6.3.5, ADR funding-orario-del-conto-simulato-dai-tassi-reali.
    settled_btc = replace(a_long(), funded_until=AT + HOUR)

    assert a_book(settled_btc, a_short()).funding_due_since() == {"BTC": AT + HOUR, "ETH": AT}
    assert a_book().funding_due_since() == {}


def test_each_hour_due_is_paid_with_its_rate_on_the_value_at_the_price_of_the_round() -> None:
    rates = {"BTC": (HourlyFundingRate(AT + HOUR, RATE), HourlyFundingRate(AT + 2 * HOUR, 2 * RATE))}
    book = a_book(a_long())

    funding = book.funded(rates, {"BTC": a_market(Decimal(100000))})

    assert funding.payments == (
        SimulatedFunding("BTC", Decimal("-0.1"), AT + HOUR),
        SimulatedFunding("BTC", Decimal("-0.2"), AT + 2 * HOUR),
    )
    assert funding.book.account.balance == Decimal("999.7")
    held = funding.book.account.position_of("BTC")
    assert held == replace(a_long(), funded_until=AT + 2 * HOUR)


def test_a_short_receives_and_the_margin_and_the_liquidation_price_stay() -> None:
    short = a_short()

    funding = a_book(short).funded(
        {"ETH": (HourlyFundingRate(AT + HOUR, RATE),)}, {"ETH": a_market(Decimal(3000), "ETH")}
    )

    assert funding.payments == (SimulatedFunding("ETH", Decimal("0.3"), AT + HOUR),)
    assert funding.book.account.balance == Decimal("1000.3")
    held = funding.book.account.position_of("ETH")
    assert held is not None
    assert (held.margin, held.liquidation_price) == (short.margin, short.liquidation_price)


def test_the_hours_already_settled_are_never_paid_twice() -> None:
    rates = {"BTC": (HourlyFundingRate(AT + HOUR, RATE),)}
    markets = {"BTC": a_market(Decimal(100000))}

    once = a_book(a_long()).funded(rates, markets).book
    twice = once.funded(rates, markets)

    assert twice.payments == ()
    assert twice.book == once


def test_a_position_without_rates_or_without_a_market_waits_for_a_next_round() -> None:
    rates = {"BTC": (HourlyFundingRate(AT + HOUR, RATE),), "ETH": (HourlyFundingRate(AT + HOUR, RATE),)}
    book = a_book(a_long(), a_short(), a_long(coin="SOL"))

    funding = book.funded(rates, {"ETH": a_market(Decimal(3000), "ETH"), "SOL": a_market(Decimal(100), "SOL")})

    assert [payment.coin for payment in funding.payments] == ["ETH"]
    assert funding.book.funding_due_since() == {"BTC": AT, "ETH": AT + HOUR, "SOL": AT}


def an_eth_long(margin_mode: MarginMode = MarginMode.CROSS) -> SimulatedPosition:
    return SimulatedPosition(
        "ETH",
        Direction.LONG,
        Decimal(1),
        10,
        Decimal(1000),
        Decimal(100),
        Decimal("0.02"),
        funded_until=AT,
        margin_mode=margin_mode,
    )


def a_common_long() -> SimulatedPosition:
    return replace(a_long(leverage=10), margin_mode=MarginMode.CROSS)


def both_prices(btc: int, eth: int = 1000) -> dict[str, Market]:
    return {"BTC": a_market(Decimal(btc)), "ETH": a_market(Decimal(eth), "ETH")}


def a_common_book(balance: int, *positions: SimulatedPosition) -> SimulatedBook:
    return SimulatedBook(SimulatedAccount(Decimal(balance), positions))


@pytest.mark.parametrize("margin_mode", [MarginMode.ISOLATED, MarginMode.CROSS])
def test_a_position_opens_with_the_margin_mode_set_with_the_leverage(margin_mode: MarginMode) -> None:
    order = MarketOrder("BTC", Direction.LONG, Decimal("0.002"), Slippage.default())

    book, _ = a_book().with_leverage("BTC", 3, margin_mode).executed(ENGINE, a_market(), order, AT)

    [position] = book.account.positions
    assert position.margin_mode is margin_mode


def test_a_later_leverage_without_margin_mode_brings_the_asset_back_to_isolated() -> None:
    book = a_book().with_leverage("BTC", 3, MarginMode.CROSS).with_leverage("BTC", 3)

    assert book.account.cross_assets == frozenset()


def test_an_order_at_limit_filled_later_opens_with_the_margin_mode_of_its_asset() -> None:
    order = LimitOrder("BTC", Direction.LONG, Decimal("0.01"), Decimal(89000))
    waiting = a_book().with_leverage("BTC", 2, MarginMode.CROSS).with_limit_order(ENGINE, a_book_market(), order, AT)

    traded_range = TradedRange((TradedSpan(AT, Decimal(88000), Decimal(89500)),), AT + timedelta(minutes=1))

    settlement = waiting.traded(ENGINE, {"BTC": traded_range}, AT)

    [position] = settlement.book.account.positions
    assert position.margin_mode is MarginMode.CROSS


def test_a_position_in_common_beyond_its_margin_stays_while_the_account_covers_it() -> None:
    book = a_common_book(1000, a_common_long(), an_eth_long())

    settlement = book.settled(ENGINE, both_prices(80000), AT)

    assert settlement.fills == ()
    assert [position.coin for position in settlement.book.account.positions] == ["BTC", "ETH"]


def test_the_positions_in_common_are_liquidated_together_at_the_prices_read() -> None:
    book = a_common_book(200, a_common_long(), an_eth_long())

    settlement = book.settled(ENGINE, both_prices(70000, 1010), AT)

    fills = {settled.fill.coin: settled.fill for settled in settlement.fills}
    assert settlement.book.account.positions == ()
    assert (fills["BTC"].price, fills["ETH"].price) == (Decimal(70000), Decimal(1010))
    assert all(fill.liquidation and not fill.fee for fill in fills.values())
    assert settlement.book.account.balance == Decimal(10)


@pytest.mark.parametrize("price", [70000, 60000])
def test_the_liquidation_of_the_account_never_brings_the_balance_below_zero(price: int) -> None:
    book = a_common_book(200, a_common_long(), an_eth_long())

    settlement = book.settled(ENGINE, both_prices(price), AT)

    assert settlement.book.account.balance == 0
    assert sum((settled.fill.realized_pnl for settled in settlement.fills), Decimal(0)) == Decimal(-200)


def test_the_liquidation_of_the_account_happens_at_the_maintenance_margin_itself() -> None:
    position = replace(an_eth_long(), maintenance_rate=Decimal("0.02"))
    at_maintenance = a_common_book(118, position)  # 118 - 100 = 18 = 0.02 * 900

    settlement = at_maintenance.settled(ENGINE, {"ETH": a_market(Decimal(900), "ETH")}, AT)

    assert settlement.book.account.positions == ()


def test_the_liquidation_in_common_leaves_the_isolated_positions_and_their_margin() -> None:
    isolated = an_eth_long(MarginMode.ISOLATED)
    book = a_common_book(300, a_common_long(), isolated)

    settlement = book.settled(ENGINE, both_prices(50000), AT)

    assert [position.coin for position in settlement.book.account.positions] == ["ETH"]
    assert settlement.book.account.balance == isolated.margin


def test_the_margin_of_the_orders_waiting_does_not_guarantee_the_positions_in_common() -> None:
    order = LimitOrder("ETH", Direction.LONG, Decimal(1), Decimal(900))
    book = a_common_book(500, a_common_long())
    covered = book.settled(ENGINE, {"BTC": a_market(Decimal(60000))}, AT)
    held = replace(book, orders=(SimulatedLimitOrder(order, 2, Decimal(0), 25, AT, AT),))

    uncovered = held.settled(ENGINE, {"BTC": a_market(Decimal(60000))}, AT)

    assert covered.fills == ()
    assert [settled.fill.liquidation for settled in uncovered.fills] == [True]


def test_the_stop_of_a_position_in_common_is_executed_before_the_account_is_liquidated() -> None:
    stop = SimulatedProtection("1", STOP)
    book = replace(a_common_book(200, a_common_long()), protections=(stop,))

    settlement = book.settled(ENGINE, {"BTC": a_market(Decimal(70000))}, AT)

    [settled] = settlement.fills
    assert (settled.client_order_id, settled.fill.liquidation) == (STOP.client_order_id, False)


def test_a_stop_beyond_the_balance_closes_the_last_position_in_common_leaving_nothing_owed() -> None:
    book = replace(a_common_book(100, a_common_long()), protections=(SimulatedProtection("1", STOP),))

    settlement = book.settled(ENGINE, {"BTC": a_market(Decimal(60000))}, AT)

    assert settlement.book.account.balance == 0


def sized(order_id: str, trigger: int, size: str, direction: Direction = Direction.LONG) -> SimulatedProtection:
    order = ProtectionOrder("BTC", ProtectionKind.STOP_LOSS, direction, Decimal(trigger), size=Decimal(size))
    return SimulatedProtection(order_id, order)


def test_the_protections_of_the_quotas_execute_each_for_its_quantity() -> None:
    waiting = (sized("1", 89000, "0.004"), sized("2", 88500, "0.002"), sized("3", 80000, "0.001"))

    settlement = a_book(a_long(), protections=waiting).settled(ENGINE, {"BTC": a_market(Decimal(88000))}, AT)

    left = settlement.book.account.position_of("BTC")
    assert left is not None
    assert (left.size, left.mark) == (Decimal("0.004"), Decimal(88000))
    assert [settled.fill.size for settled in settlement.fills] == [Decimal("0.004"), Decimal("0.002")]
    assert [protection.order_id for protection in settlement.book.protections] == ["3"]


def test_a_protection_beyond_the_position_left_has_nothing_to_close() -> None:
    waiting = (sized("1", 89000, "0.01"), sized("2", 88500, "0.002"))

    settlement = a_book(a_long(), protections=waiting).settled(ENGINE, {"BTC": a_market(Decimal(88000))}, AT)

    assert settlement.book.account.position_of("BTC") is None
    assert settlement.book.protections == ()
    assert len(settlement.fills) == 1


def test_a_protection_of_the_side_the_position_turned_from_closes_nothing() -> None:
    waiting = (sized("1", 95000, "0.004", Direction.SHORT),)

    settlement = a_book(a_long(), protections=waiting).settled(ENGINE, {"BTC": a_market(Decimal(96000))}, AT)

    assert settlement.fills == ()
