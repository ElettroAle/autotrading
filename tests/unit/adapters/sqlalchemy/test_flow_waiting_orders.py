from datetime import UTC, datetime
from decimal import Decimal

import pytest

from autotrading.adapters.outbound.sqlalchemy.flow_waiting_orders import flow_waiting_order_of
from autotrading.domain.flows.trade_side import TradeSide

EXPIRES_AT = datetime(2026, 12, 11, 14, 15, tzinfo=UTC)


@pytest.mark.parametrize(
    ("direction", "reduce_only", "quota_entry_price", "side", "opening"),
    [
        ("long", False, None, TradeSide.LONG, True),
        ("long", True, None, TradeSide.LONG, False),
        # R1.1.10: the closing of a long quota is sent short, and is shown on the side of the position it closes.
        ("short", False, Decimal(90000), TradeSide.LONG, False),
    ],
    ids=["opening", "closing", "closing of a quota"],
)
def test_a_waiting_order_is_shown_on_the_side_of_its_position(
    direction: str, reduce_only: bool, quota_entry_price: Decimal | None, side: TradeSide, opening: bool
) -> None:
    row = {
        "coin": "BTC",
        "direction": direction,
        "reduce_only": reduce_only,
        "quota_entry_price": quota_entry_price,
        "price": Decimal(90000),
        "size": Decimal("0.5"),
        "filled_size": Decimal(0),
        "leverage": 2,
        "expires_at": EXPIRES_AT,
    }

    shown = flow_waiting_order_of(row)  # type: ignore[arg-type]  # the columns of a row, as the database gives them

    assert (shown.side, shown.opening) == (side, opening)
