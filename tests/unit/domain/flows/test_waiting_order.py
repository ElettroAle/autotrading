from datetime import UTC, datetime
from decimal import Decimal

import pytest

from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.flows.waiting_order import FlowWaitingOrder

EXPIRES_AT = datetime(2026, 12, 11, 14, 0, tzinfo=UTC)


def waiting(side: TradeSide = TradeSide.LONG, *, opening: bool = True, filled: str = "0") -> FlowWaitingOrder:
    return FlowWaitingOrder("BTC", side, opening, Decimal(90000), Decimal("0.002"), Decimal(filled), 2, EXPIRES_AT)


@pytest.mark.parametrize(
    ("side", "opening", "order_side"),
    [
        (TradeSide.LONG, True, "acquisto"),
        (TradeSide.SHORT, True, "vendita"),
        (TradeSide.LONG, False, "vendita"),
        (TradeSide.SHORT, False, "acquisto"),
    ],
)
def test_the_side_of_the_order_follows_the_position_and_whether_it_opens_it(
    side: TradeSide, opening: bool, order_side: str
) -> None:
    assert waiting(side, opening=opening).order_side == order_side


def test_an_order_is_told_as_an_opening_or_a_closing() -> None:
    assert waiting().kind == "apertura"
    assert waiting(opening=False).kind == "chiusura"


def test_an_opening_commits_the_margin_of_what_is_left_to_execute() -> None:
    assert waiting().committed_margin == Decimal(90)
    assert waiting(filled="0.001").committed_margin == Decimal(45)
    assert waiting(filled="0.001").committed_value == Decimal(90)


def test_a_closing_commits_nothing() -> None:
    assert waiting(opening=False).committed_margin == Decimal(0)
    assert waiting(opening=False).committed_value == Decimal(0)
