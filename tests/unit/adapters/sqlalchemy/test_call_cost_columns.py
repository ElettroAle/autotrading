"""The three columns of the cost of a call, the same on the cycles of the flows and of the trials (R1.4.6)."""

from decimal import Decimal

import pytest

from autotrading.adapters.outbound.sqlalchemy.call_cost_columns import call_cost_columns, call_cost_of
from autotrading.domain.flows.call_cost import CallCost


@pytest.mark.parametrize("cost", [CallCost(10, 2, Decimal("0.01")), CallCost(10, 2, None), None])
def test_the_columns_of_a_cost_give_it_back(cost: CallCost | None) -> None:
    assert call_cost_of(call_cost_columns(cost)) == cost


def test_a_call_without_cost_has_its_columns_empty() -> None:
    assert call_cost_columns(None) == {"input_tokens": None, "output_tokens": None, "cost_usd": None}
