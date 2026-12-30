"""The value of a flow between two cycles, from the state attributed to it (R2.2.8)."""

from datetime import UTC, datetime
from decimal import Decimal

from autotrading.domain.flows.account_activity import AccountPosition
from autotrading.domain.flows.equity_reading import EquityReading
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.flow_state import FlowState
from autotrading.domain.flows.trade_side import TradeSide

READ_AT = datetime(2026, 11, 12, 10, 5, tzinfo=UTC)


def test_the_value_read_is_the_total_value_of_the_attributed_state() -> None:
    position = AccountPosition(
        "BTC", TradeSide.LONG, Decimal(1), Decimal(20), Decimal(7), 1, Decimal(100), Decimal(107)
    )
    state = FlowState(FlowId.new(), "USDC", Decimal(300), (position,), Decimal(4), Decimal(1), Decimal("-0.5"))

    value = EquityReading.of_state(READ_AT, state)

    assert value == EquityReading(state.flow_id.value, READ_AT, Decimal("309.5"))
