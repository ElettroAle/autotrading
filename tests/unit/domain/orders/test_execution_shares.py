"""How an order a flow sent at limit was executed once it is concluded (R1.5.6)."""

from datetime import UTC, datetime
from decimal import Decimal

from autotrading.domain.orders.execution import Execution
from autotrading.domain.orders.execution_shares import ExecutionShares, executed_whole

AT = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
AT_LIMIT = Execution(Decimal("0.001"), Decimal(90000), Decimal("0.03"), Decimal(0), AT)
AT_MARKET = Execution(Decimal("0.001"), Decimal(90100), Decimal("0.04"), Decimal(0), AT)


def test_an_order_executed_in_two_parts_tells_its_average_price_and_each_share() -> None:
    assert ExecutionShares.of(AT_LIMIT, AT_MARKET) == ExecutionShares(
        Decimal(90050), Decimal("0.001"), Decimal("0.001")
    )


def test_an_order_the_book_took_for_the_whole_has_nothing_at_the_market_price() -> None:
    assert ExecutionShares.of(AT_LIMIT, None) == ExecutionShares(Decimal(90000), Decimal("0.001"), Decimal(0))


def test_an_order_never_executed_at_its_price_went_to_the_market_for_the_whole() -> None:
    assert ExecutionShares.of(None, AT_MARKET) == ExecutionShares(Decimal(90100), Decimal(0), Decimal("0.001"))


def test_the_parts_of_the_shares_are_the_average_price_then_what_went_at_limit_and_at_the_market_price() -> None:
    shares = ExecutionShares(Decimal(90050), Decimal("0.001"), Decimal("0.002"))

    assert shares.parts() == (Decimal(90050), Decimal("0.001"), Decimal("0.002"))


def test_an_order_the_exchange_executed_nothing_of_has_no_shares() -> None:
    assert ExecutionShares.of(None, None) is None
    assert executed_whole(None, None) is None


def test_the_whole_of_an_order_is_its_two_parts_joined() -> None:
    assert executed_whole(AT_LIMIT, AT_MARKET) == AT_LIMIT.joined_with(AT_MARKET)
    assert executed_whole(AT_LIMIT, None) == AT_LIMIT
    assert executed_whole(None, AT_MARKET) == AT_MARKET
