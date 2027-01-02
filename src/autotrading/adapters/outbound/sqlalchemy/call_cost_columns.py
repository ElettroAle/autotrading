"""The columns of the cost of a call to a model, the same on the cycles of the flows and of the trials (R1.4.6)."""

from collections.abc import Mapping
from decimal import Decimal
from typing import TypedDict, cast

from sqlalchemy import RowMapping

from autotrading.domain.flows.call_cost import CallCost


class _CallCostColumns(TypedDict):
    input_tokens: int | None
    output_tokens: int | None
    cost_usd: Decimal | None


def call_cost_columns(cost: CallCost | None) -> _CallCostColumns:
    if cost is None:
        return _CallCostColumns(input_tokens=None, output_tokens=None, cost_usd=None)
    return _CallCostColumns(input_tokens=cost.input_tokens, output_tokens=cost.output_tokens, cost_usd=cost.cost_usd)


def call_cost_of(columns: RowMapping | Mapping[str, object]) -> CallCost | None:
    """No cost for a row without the usage of the call."""
    row = cast("_CallCostColumns", columns)
    input_tokens, output_tokens = row["input_tokens"], row["output_tokens"]
    if input_tokens is None or output_tokens is None:
        return None
    return CallCost(input_tokens, output_tokens, row["cost_usd"])
