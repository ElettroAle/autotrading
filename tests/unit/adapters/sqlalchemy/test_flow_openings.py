"""The summary of the executed orders of one opening, without the database (ADR
apertura-del-flusso-come-somma-degli-ordini-dello-stesso-ciclo).
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from autotrading.adapters.outbound.sqlalchemy.flow_openings import _opening_of
from autotrading.domain.flows.closed_position import PositionEnd
from autotrading.domain.flows.stop_outcome import PositionOpening
from autotrading.domain.flows.trade_side import TradeSide

CYCLE = datetime(2026, 11, 12, 12, tzinfo=UTC)


def a_part(  # noqa: PLR0917 - a row of an executed order: what was executed, at which leverage and when
    size: str, price: str, fee: str, executed_at: datetime, leverage: int = 2, direction: str = "short"
) -> dict[str, object]:
    return {
        "direction": direction,
        "leverage": leverage,
        "filled_size": Decimal(size),
        "average_price": Decimal(price),
        "fee": Decimal(fee),
        "executed_at": executed_at,
        "cycle_planned_at": CYCLE,
    }


def test_a_single_order_is_the_opening_with_margin_at_price_over_leverage() -> None:
    part = a_part("0.0002", "100030.5", "0.009003", CYCLE, direction="long")

    opening = _opening_of([part])  # type: ignore[list-item]  # a dict stands for the row mapping of a query

    assert opening == PositionOpening(
        TradeSide.LONG,
        2,
        Decimal("0.0002") * Decimal("100030.5") / 2,
        PositionEnd(Decimal("100030.5"), CYCLE, CYCLE),
        Decimal("0.009003"),
    )


def test_the_parts_of_an_opening_add_margin_and_fees_and_average_the_price_by_size() -> None:
    limit = a_part("6", "58.00", "0.05", CYCLE + timedelta(minutes=1))
    rest = a_part("4", "58.50", "0.10", CYCLE + timedelta(minutes=5))

    opening = _opening_of([rest, limit])  # type: ignore[list-item]  # a dict stands for the row mapping of a query

    assert (opening.end.price, opening.margin, opening.fee) == (Decimal("58.2"), Decimal(291), Decimal("0.15"))


def test_the_opening_starts_at_its_first_execution_in_its_cycle() -> None:
    limit = a_part("6", "58.00", "0.05", CYCLE + timedelta(minutes=1))
    rest = a_part("4", "58.50", "0.10", CYCLE + timedelta(minutes=5))

    opening = _opening_of([rest, limit])  # type: ignore[list-item]  # a dict stands for the row mapping of a query

    assert opening.end == PositionEnd(Decimal("58.2"), CYCLE + timedelta(minutes=1), CYCLE)


def test_the_margin_of_each_part_is_at_its_own_leverage_and_the_latest_gives_side_and_leverage() -> None:
    first = a_part("1", "100", "0", CYCLE, leverage=1)
    latest = a_part("1", "100", "0", CYCLE + timedelta(minutes=5), leverage=4)

    opening = _opening_of([latest, first])  # type: ignore[list-item]  # a dict stands for the row mapping of a query

    assert (opening.side, opening.leverage, opening.margin) == (TradeSide.SHORT, 4, Decimal(125))
