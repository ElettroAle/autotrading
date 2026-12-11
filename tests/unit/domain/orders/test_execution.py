from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from autotrading.domain.orders.errors import EmptyExecutionError
from autotrading.domain.orders.execution import Execution

AT = datetime(2026, 11, 10, tzinfo=UTC)


def test_an_execution_keeps_what_the_exchange_read() -> None:
    execution = Execution(Decimal("0.0002"), Decimal(100030), Decimal("0.009"), Decimal("-0.5"), AT)

    assert (execution.filled_size, execution.average_price, execution.fee, execution.realized_pnl) == (
        Decimal("0.0002"),
        Decimal(100030),
        Decimal("0.009"),
        Decimal("-0.5"),
    )


@pytest.mark.parametrize("size", [Decimal(0), Decimal("-0.1")])
def test_an_execution_without_size_is_refused(size: Decimal) -> None:
    with pytest.raises(EmptyExecutionError):
        Execution(size, Decimal(1), Decimal(0), Decimal(0), AT)


def test_the_value_of_an_execution_is_its_size_at_its_average_price() -> None:
    execution = Execution(Decimal("0.0002"), Decimal(100030), Decimal("0.009"), Decimal("-0.5"), AT)

    assert execution.value == Decimal("20.006")


def test_two_parts_of_an_order_join_at_their_average_price_with_fees_and_result_added() -> None:
    at_limit = Execution(Decimal("0.001"), Decimal(90000), Decimal("0.03"), Decimal(1), AT)
    at_market = Execution(Decimal("0.003"), Decimal(90100), Decimal("0.04"), Decimal(2), AT + timedelta(minutes=240))

    whole = at_limit.joined_with(at_market)

    assert (whole.filled_size, whole.average_price) == (Decimal("0.004"), Decimal(90075))
    assert (whole.fee, whole.realized_pnl) == (Decimal("0.07"), Decimal(3))
    assert whole.executed_at == AT + timedelta(minutes=240)
    assert whole.value == at_limit.value + at_market.value
