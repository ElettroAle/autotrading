from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.errors import (
    InsufficientMarginError,
    LeverageAboveMaximumError,
    LimitOrderWouldCrossBookError,
    OrderBelowMinimumValueError,
    OrderSizeOffStepError,
    ReduceOnlyWithoutPositionError,
)
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.market_depth import DepthLevel, MarketDepth
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.protection_kind import ProtectionKind
from autotrading.domain.orders.protection_order import ProtectionOrder
from autotrading.domain.orders.rejection import Rejection
from autotrading.domain.orders.simulation.simulated_account import SimulatedAccount
from autotrading.domain.orders.simulation.simulated_execution import SimulatedExecution
from autotrading.domain.orders.simulation.simulated_limit_order import SimulatedLimitOrder
from autotrading.domain.orders.simulation.simulated_position import SimulatedPosition
from autotrading.domain.orders.slippage import Slippage

AT = datetime(2026, 11, 22, 12, tzinfo=UTC)
OPENED_AT = datetime(2026, 11, 22, 10, 20, tzinfo=UTC)
FEE_RATE = Decimal("0.00045")
ENGINE = SimulatedExecution(Slippage(Decimal("0.001")))


def a_market(price: Decimal = Decimal(90000)) -> Market:
    return Market("BTC", 40, 5, price, Decimal(10), price_significant_figures=5, taker_fee_rate=FEE_RATE)


def an_order(size: str = "0.00222", direction: Direction = Direction.LONG, *, reduce_only: bool = False) -> MarketOrder:
    return MarketOrder("BTC", direction, Decimal(size), Slippage.default(), reduce_only=reduce_only)


def an_account(*positions: SimulatedPosition, balance: Decimal = Decimal(1000)) -> SimulatedAccount:
    return SimulatedAccount(balance, positions)


def a_long(size: str = "0.00222", leverage: int = 2) -> SimulatedPosition:
    return SimulatedPosition(
        "BTC",
        Direction.LONG,
        Decimal(size),
        leverage,
        Decimal(90000),
        Decimal("99.9"),
        Decimal("0.0125"),
        funded_until=OPENED_AT,
    )


def test_an_opening_buys_at_the_current_price_with_the_slippage() -> None:
    trade = ENGINE.market_order(an_account(), a_market(), an_order(), 2, AT)

    assert trade.fill.price == Decimal(90090)
    assert trade.fill.size == Decimal("0.00222")
    assert trade.fill.is_buy


def test_an_opening_sell_executes_below_the_current_price() -> None:
    trade = ENGINE.market_order(an_account(), a_market(), an_order(direction=Direction.SHORT), 2, AT)

    assert trade.fill.price == Decimal(89910)
    assert not trade.fill.is_buy


def test_the_slippage_never_goes_beyond_the_one_the_order_accepts() -> None:
    engine = SimulatedExecution(Slippage(Decimal("0.2")))

    trade = engine.market_order(an_account(), a_market(), an_order(), 2, AT)

    assert trade.fill.price == Decimal(94500)


def test_the_fee_is_the_rate_of_the_market_on_the_executed_value() -> None:
    trade = ENGINE.market_order(an_account(), a_market(), an_order(), 2, AT)

    assert trade.fill.fee == Decimal("0.00222") * Decimal(90090) * FEE_RATE


def test_an_opening_takes_only_the_fee_from_the_balance() -> None:
    trade = ENGINE.market_order(an_account(), a_market(), an_order(), 2, AT)

    assert trade.account.balance == Decimal(1000) - trade.fill.fee


def test_an_opening_holds_the_margin_of_its_leverage() -> None:
    trade = ENGINE.market_order(an_account(), a_market(), an_order(), 2, AT)

    position = trade.account.position_of("BTC")
    assert position is not None
    assert position.margin == Decimal("0.00222") * Decimal(90090) / 2
    assert position.leverage == 2
    assert position.entry_price == Decimal(90090)
    assert trade.account.available_margin == trade.account.balance - position.margin


def test_the_maintenance_rate_is_half_the_margin_at_the_maximum_leverage() -> None:
    trade = ENGINE.market_order(an_account(), a_market(), an_order(), 2, AT)

    position = trade.account.position_of("BTC")
    assert position is not None
    assert position.maintenance_rate == Decimal("0.0125")


def test_an_order_below_the_minimum_value_is_refused() -> None:
    with pytest.raises(OrderBelowMinimumValueError):
        ENGINE.market_order(an_account(), a_market(), an_order("0.0001"), 2, AT)


def test_a_size_off_the_step_is_refused() -> None:
    with pytest.raises(OrderSizeOffStepError):
        ENGINE.market_order(an_account(), a_market(), an_order("0.000221"), 2, AT)


def test_a_leverage_above_the_maximum_is_refused() -> None:
    with pytest.raises(LeverageAboveMaximumError):
        ENGINE.market_order(an_account(), a_market(), an_order(), 50, AT)


def test_an_opening_beyond_the_available_margin_is_refused() -> None:
    with pytest.raises(InsufficientMarginError):
        ENGINE.market_order(an_account(balance=Decimal(50)), a_market(), an_order(), 2, AT)


def test_a_reduce_only_order_without_a_position_is_refused() -> None:
    with pytest.raises(ReduceOnlyWithoutPositionError):
        ENGINE.market_order(an_account(), a_market(), an_order(reduce_only=True), 2, AT)


def test_a_reduce_only_order_in_the_direction_of_the_position_finds_nothing_to_reduce() -> None:
    account = an_account(
        SimulatedPosition(
            "BTC",
            Direction.SHORT,
            Decimal("0.001"),
            2,
            Decimal(90000),
            Decimal(45),
            Decimal("0.0125"),
            funded_until=OPENED_AT,
        )
    )

    with pytest.raises(ReduceOnlyWithoutPositionError):
        ENGINE.market_order(account, a_market(), an_order(reduce_only=True), 2, AT)


def test_closing_realizes_the_pnl_and_releases_the_margin() -> None:
    trade = ENGINE.market_order(an_account(a_long()), a_market(Decimal(91000)), an_order(reduce_only=True), 2, AT)

    exit_price = Decimal(91000) * (1 - Decimal("0.001"))
    assert trade.fill.price == exit_price
    assert trade.fill.realized_pnl == (exit_price - Decimal(90000)) * Decimal("0.00222")
    assert trade.account.position_of("BTC") is None
    assert trade.account.balance == Decimal(1000) + trade.fill.realized_pnl - trade.fill.fee


def test_a_closing_never_goes_beyond_the_position() -> None:
    trade = ENGINE.market_order(an_account(a_long()), a_market(), an_order("0.01", reduce_only=True), 2, AT)

    assert trade.fill.size == Decimal("0.00222")


def test_a_closing_below_the_minimum_value_is_admitted() -> None:
    trade = ENGINE.market_order(an_account(a_long("0.0001")), a_market(), an_order("0.0001", reduce_only=True), 2, AT)

    assert trade.account.position_of("BTC") is None


def test_a_partial_closing_keeps_the_rest_with_its_share_of_the_margin() -> None:
    trade = ENGINE.market_order(an_account(a_long("0.004")), a_market(), an_order("0.001", reduce_only=True), 2, AT)

    position = trade.account.position_of("BTC")
    assert position is not None
    assert position.size == Decimal("0.003")
    assert position.margin == Decimal("99.9") * Decimal("0.003") / Decimal("0.004")


def test_an_opening_on_the_same_side_adds_at_the_average_price() -> None:
    trade = ENGINE.market_order(an_account(a_long()), a_market(), an_order(), 2, AT)

    position = trade.account.position_of("BTC")
    assert position is not None
    assert position.size == Decimal("0.00444")
    assert position.entry_price == (Decimal(90000) + Decimal(90090)) / 2
    assert position.margin == Decimal("99.9") + Decimal("0.00222") * Decimal(90090) / 2


def test_an_opening_on_the_other_side_closes_first_and_opens_the_rest() -> None:
    trade = ENGINE.market_order(an_account(a_long()), a_market(), an_order("0.00444", Direction.SHORT), 2, AT)

    position = trade.account.position_of("BTC")
    assert position is not None
    assert position.direction is Direction.SHORT
    assert position.size == Decimal("0.00222")
    assert trade.fill.realized_pnl == (Decimal(89910) - Decimal(90000)) * Decimal("0.00222")


def test_a_new_position_owes_the_funding_of_the_hours_after_its_opening() -> None:
    # R6.3.5, ADR funding-orario-del-conto-simulato-dai-tassi-reali.
    opened = ENGINE.market_order(an_account(), a_market(), an_order(), 2, AT).account.position_of("BTC")
    reversing = ENGINE.market_order(an_account(a_long()), a_market(), an_order("0.00444", Direction.SHORT), 2, AT)
    reversed_position = reversing.account.position_of("BTC")

    assert opened is not None
    assert opened.funded_until == AT
    assert reversed_position is not None
    assert (reversed_position.direction, reversed_position.funded_until) == (Direction.SHORT, AT)


def test_a_position_added_to_or_reduced_keeps_the_last_hour_of_its_funding() -> None:
    added = ENGINE.market_order(an_account(a_long()), a_market(), an_order(), 2, AT).account.position_of("BTC")
    reduced = ENGINE.market_order(
        an_account(a_long("0.004")), a_market(), an_order("0.001", reduce_only=True), 2, AT
    ).account.position_of("BTC")

    assert added is not None
    assert reduced is not None
    assert (added.funded_until, reduced.funded_until) == (OPENED_AT, OPENED_AT)


def test_the_fill_records_the_position_before_it() -> None:
    trade = ENGINE.market_order(an_account(a_long()), a_market(), an_order(reduce_only=True), 2, AT)

    assert trade.fill.start_position == Decimal("0.00222")
    assert trade.fill.executed_at == AT
    assert not trade.fill.liquidation


def test_a_protection_closes_the_whole_position_at_the_market() -> None:
    stop = ProtectionOrder("BTC", ProtectionKind.STOP_LOSS, Direction.LONG, Decimal(88000))

    trade = ENGINE.protection(an_account(a_long()), a_market(Decimal(88000)), stop, AT)

    assert trade.account.position_of("BTC") is None
    assert trade.fill.realized_pnl < 0
    assert trade.account.balance == Decimal(1000) + trade.fill.realized_pnl - trade.fill.fee


def test_a_liquidation_loses_the_margin_at_the_liquidation_price_without_fee() -> None:
    position = a_long(leverage=10)

    trade = ENGINE.liquidation(an_account(position), position, AT)

    assert trade.fill.liquidation
    assert trade.fill.price == position.liquidation_price
    assert trade.fill.fee == 0
    assert trade.account.position_of("BTC") is None
    assert trade.account.balance == Decimal(1000) + trade.fill.realized_pnl


def test_a_liquidation_never_takes_more_than_the_margin() -> None:
    position = a_long(leverage=10)

    trade = ENGINE.liquidation(an_account(position), position, AT)

    assert trade.fill.realized_pnl >= -position.margin


def levels(*pairs: tuple[str, str]) -> tuple[DepthLevel, ...]:
    return tuple(DepthLevel(Decimal(price), Decimal(size)) for price, size in pairs)


def a_market_with_book(bids: tuple[DepthLevel, ...] = (), asks: tuple[DepthLevel, ...] = ()) -> Market:
    return replace(a_market(), depth=MarketDepth(bids, asks))


def test_a_buy_executes_at_the_average_price_of_the_asks_of_the_book() -> None:
    market = a_market_with_book(asks=levels(("90000", "0.001"), ("90030", "0.002")))

    trade = ENGINE.market_order(an_account(), market, an_order("0.003"), 2, AT)

    assert trade.fill.price == Decimal(90020)
    assert trade.fill.fee == Decimal("0.003") * Decimal(90020) * FEE_RATE


def test_a_sell_executes_at_the_average_price_of_the_bids_of_the_book() -> None:
    market = a_market_with_book(bids=levels(("89990", "0.002"), ("89960", "0.002")))

    trade = ENGINE.market_order(an_account(a_long("0.003")), market, an_order("0.003", reduce_only=True), 2, AT)

    assert trade.fill.price == Decimal(89980)


def test_the_part_beyond_the_levels_executes_at_the_last_one_with_the_slippage_of_the_simulation() -> None:
    market = a_market_with_book(asks=levels(("90000", "0.001")))

    trade = ENGINE.market_order(an_account(), market, an_order("0.002"), 2, AT)

    assert trade.fill.price == Decimal(90045)


def test_a_buy_on_the_book_never_goes_beyond_the_slippage_the_order_accepts() -> None:
    market = a_market_with_book(asks=levels(("99000", "0.003")))

    trade = ENGINE.market_order(an_account(), market, an_order("0.003"), 2, AT)

    assert trade.fill.price == Decimal(94500)


def test_a_sell_on_the_book_never_goes_beyond_the_slippage_the_order_accepts() -> None:
    market = a_market_with_book(bids=levels(("80000", "0.003")))

    trade = ENGINE.market_order(an_account(a_long("0.003")), market, an_order("0.003", reduce_only=True), 2, AT)

    assert trade.fill.price == Decimal(85500)


def test_a_book_without_levels_on_the_side_of_the_order_leaves_the_slippage_of_the_simulation() -> None:
    market = a_market_with_book(bids=levels(("89990", "0.002")))

    trade = ENGINE.market_order(an_account(), market, an_order("0.003"), 2, AT)

    assert trade.fill.price == Decimal(90090)


def test_a_protection_closes_with_the_slippage_of_the_simulation_whatever_the_book() -> None:
    stop = ProtectionOrder("BTC", ProtectionKind.STOP_LOSS, Direction.LONG, Decimal(88000))
    market = replace(a_market(Decimal(88000)), depth=MarketDepth(levels(("88000", "1")), ()))

    trade = ENGINE.protection(an_account(a_long()), market, stop, AT)

    assert trade.fill.price == Decimal(87912)


def test_a_closing_larger_than_the_position_is_priced_on_the_size_it_executes() -> None:
    market = a_market_with_book(bids=levels(("89990", "0.002"), ("89000", "0.01")))

    trade = ENGINE.market_order(an_account(a_long("0.002")), market, an_order("0.003", reduce_only=True), 2, AT)

    assert trade.fill.size == Decimal("0.002")
    assert trade.fill.price == Decimal(89990)


MAKER_FEE_RATE = Decimal("0.00015")
BOOK = MarketDepth(bids=(DepthLevel(Decimal(90000), Decimal(1)),), asks=(DepthLevel(Decimal(90010), Decimal(1)),))


def a_book_market(depth: MarketDepth | None = BOOK) -> Market:
    return replace(a_market(Decimal(90005)), depth=depth, maker_fee_rate=MAKER_FEE_RATE)


def a_limit(
    price: str = "90000", direction: Direction = Direction.LONG, size: str = "0.002", *, reduce_only: bool = False
) -> LimitOrder:
    return LimitOrder("BTC", direction, Decimal(size), Decimal(price), reduce_only=reduce_only)


def a_waiting(order: LimitOrder, leverage: int = 2) -> SimulatedLimitOrder:
    return SimulatedLimitOrder(order, leverage, MAKER_FEE_RATE, 40, AT, AT)


def test_an_order_at_limit_waits_from_the_instant_it_is_sent_with_the_rules_of_its_market() -> None:
    order = a_limit()

    waiting = ENGINE.limit_order(an_account(), a_book_market(), order, 2, AT)

    assert waiting == SimulatedLimitOrder(order, 2, MAKER_FEE_RATE, 40, AT, AT)


@pytest.mark.parametrize(
    ("direction", "price"),
    [(Direction.LONG, "90010"), (Direction.LONG, "90020"), (Direction.SHORT, "90000"), (Direction.SHORT, "89990")],
)
def test_an_order_at_limit_that_would_cross_the_book_is_refused_as_the_real_exchange_refuses_it(
    direction: Direction, price: str
) -> None:
    with pytest.raises(LimitOrderWouldCrossBookError) as refused:
        ENGINE.limit_order(an_account(), a_book_market(), a_limit(price, direction), 2, AT)

    assert Rejection.of(str(refused.value)).crossed_book
    assert (refused.value.coin, refused.value.best_bid, refused.value.best_ask) == (
        "BTC",
        Decimal(90000),
        Decimal(90010),
    )


@pytest.mark.parametrize(("direction", "price"), [(Direction.LONG, "90009"), (Direction.SHORT, "90001")])
def test_an_order_at_limit_inside_the_spread_waits(direction: Direction, price: str) -> None:
    assert ENGINE.limit_order(an_account(), a_book_market(), a_limit(price, direction), 2, AT).order.price == Decimal(
        price
    )


@pytest.mark.parametrize("depth", [None, MarketDepth((), ())])
def test_an_order_at_limit_on_a_market_without_levels_crosses_nothing(depth: MarketDepth | None) -> None:
    waiting = ENGINE.limit_order(an_account(), a_book_market(depth), a_limit("95000"), 2, AT)

    assert waiting.order.price == Decimal(95000)


def test_an_order_at_limit_respects_the_rules_of_the_market() -> None:
    with pytest.raises(LeverageAboveMaximumError):
        ENGINE.limit_order(an_account(), a_book_market(), a_limit(), 41, AT)
    with pytest.raises(OrderSizeOffStepError):
        ENGINE.limit_order(an_account(), a_book_market(), a_limit(size="0.000001"), 2, AT)
    with pytest.raises(OrderBelowMinimumValueError):
        ENGINE.limit_order(an_account(), a_book_market(), a_limit(size="0.0001"), 2, AT)


def test_an_order_at_limit_whose_margin_the_account_does_not_have_is_refused() -> None:
    with pytest.raises(InsufficientMarginError):
        ENGINE.limit_order(an_account(balance=Decimal(89)), a_book_market(), a_limit(), 2, AT)

    assert ENGINE.limit_order(an_account(balance=Decimal(90)), a_book_market(), a_limit(), 2, AT).committed_margin == 90


def test_an_order_at_limit_that_only_reduces_needs_its_position_and_no_minimum_value() -> None:
    closing = a_limit("90010", size="0.0001", reduce_only=True)

    with pytest.raises(ReduceOnlyWithoutPositionError):
        ENGINE.limit_order(an_account(), a_book_market(), closing, 2, AT)

    assert ENGINE.limit_order(an_account(a_long()), a_book_market(), closing, 2, AT).committed_margin == 0


def test_an_order_at_limit_executes_whole_at_its_price_with_the_fee_of_who_adds_liquidity() -> None:
    trade = ENGINE.limit_fill(an_account(), a_waiting(a_limit()), AT)

    position = trade.account.position_of("BTC")
    assert (trade.fill.size, trade.fill.price, trade.fill.is_buy) == (Decimal("0.002"), Decimal(90000), True)
    assert trade.fill.fee == Decimal("0.002") * Decimal(90000) * MAKER_FEE_RATE
    assert trade.account.balance == Decimal(1000) - trade.fill.fee
    assert position is not None
    assert (position.margin, position.leverage, position.entry_price) == (Decimal(90), 2, Decimal(90000))
    assert position.maintenance_rate == Decimal(1) / 80


def test_an_order_at_limit_executes_even_when_its_fee_leaves_no_margin_available() -> None:
    trade = ENGINE.limit_fill(an_account(balance=Decimal(90)), a_waiting(a_limit()), AT)

    assert trade.account.available_margin < 0
    assert trade.account.position_of("BTC") is not None


def test_a_closing_at_limit_realizes_the_pnl_at_its_price_and_opens_nothing() -> None:
    closing = a_limit("91000", size="0.00222", reduce_only=True)

    trade = ENGINE.limit_fill(an_account(a_long()), a_waiting(closing), AT)

    assert trade.account.positions == ()
    assert trade.fill.realized_pnl == Decimal("0.00222") * 1000
    assert not trade.fill.is_buy
    assert trade.fill.start_position == Decimal("0.00222")


def test_a_closing_at_limit_larger_than_the_position_closes_only_the_position() -> None:
    closing = a_limit("91000", size="0.005", reduce_only=True)

    trade = ENGINE.limit_fill(an_account(a_long()), a_waiting(closing), AT)

    assert trade.fill.size == Decimal("0.00222")
    assert trade.account.positions == ()


def test_a_closing_at_limit_without_its_position_executes_nothing() -> None:
    with pytest.raises(ReduceOnlyWithoutPositionError):
        ENGINE.limit_fill(an_account(), a_waiting(a_limit("91000", reduce_only=True)), AT)


def test_a_sell_at_limit_against_a_long_closes_it_and_opens_the_rest_short() -> None:
    selling = a_limit("91000", Direction.SHORT, "0.003")

    trade = ENGINE.limit_fill(an_account(a_long()), a_waiting(selling), AT)

    position = trade.account.position_of("BTC")
    assert position is not None
    assert (position.direction, position.size) == (Direction.SHORT, Decimal("0.00078"))
    assert trade.fill.realized_pnl == Decimal("0.00222") * 1000


def test_the_protection_of_a_quota_closes_its_quantity_alone() -> None:
    stop = ProtectionOrder("BTC", ProtectionKind.STOP_LOSS, Direction.LONG, Decimal(88000), size=Decimal("0.001"))

    trade = ENGINE.protection(an_account(a_long()), a_market(Decimal(88000)), stop, AT)

    left = trade.account.position_of("BTC")
    assert left is not None
    assert (trade.fill.size, left.size) == (Decimal("0.001"), a_long().size - Decimal("0.001"))


@pytest.mark.parametrize(
    ("coin_size", "reduce_only", "cash", "accepted"),
    [
        ("0.01", False, 1000, True),
        ("0.0001", False, 1000, False),
        ("0.01", False, 10, False),
        ("0.01", True, 1000, False),
    ],
    ids=["room for it", "under the minimum", "beyond the margin", "nothing to reduce"],
)
def test_it_tells_beforehand_whether_a_market_order_would_execute(
    coin_size: str, reduce_only: bool, cash: int, accepted: bool
) -> None:
    market = Market("BTC", 50, 5, Decimal(60000), Decimal(10), 5, 1, Decimal("0.00045"))
    slippage = Slippage.percent(Decimal("0.1"))
    order = MarketOrder("BTC", Direction.LONG, Decimal(coin_size), slippage, reduce_only=reduce_only)
    at = datetime(2026, 10, 1, tzinfo=UTC)
    account = SimulatedAccount(Decimal(cash))
    assert SimulatedExecution(slippage).executes(account, market, order, 2, at) is accepted
