"""What the model calls of a trial should cost (R4.2.1)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from autotrading.domain.flows.call_cost import CallCost
from autotrading.domain.flows.flow_cost import CycleCost
from autotrading.domain.flows.trial_cost import FROM_CATALOG_PRICES, FROM_LATEST_CALLS, TrialCostEstimate

FIRST = datetime(2026, 10, 1, tzinfo=UTC)


def call(hour: int, cost_usd: str | None) -> CycleCost:
    cost = None if cost_usd is None else CallCost(1, 1, Decimal(cost_usd))
    return CycleCost(FIRST + timedelta(hours=hour), cost)


def test_a_classic_strategy_calls_no_model() -> None:
    assert TrialCostEstimate.without_model() == TrialCostEstimate(0, Decimal(0), None)


def test_the_latest_twenty_calls_of_the_flow_make_the_mean_whatever_their_order() -> None:
    past = [call(hour, "0.01" if hour <= 10 else "0.03") for hour in range(1, 21)]

    estimate = TrialCostEstimate.of(48, [*reversed(past), call(0, "100")], Decimal(5))

    assert estimate == TrialCostEstimate(48, Decimal("0.96"), FROM_LATEST_CALLS)


def test_a_call_of_unknown_cost_does_not_count() -> None:
    past = [call(0, "0.5"), call(1, None), CycleCost(FIRST, CallCost(1, 1, None))]

    assert TrialCostEstimate.of(2, past, None) == TrialCostEstimate(2, Decimal(1), FROM_LATEST_CALLS)


def test_without_calls_a_typical_request_is_priced_by_the_catalog() -> None:
    assert TrialCostEstimate.of(10, (), Decimal("0.5")) == TrialCostEstimate(10, Decimal(5), FROM_CATALOG_PRICES)


def test_without_calls_nor_prices_the_cost_is_unknown() -> None:
    assert TrialCostEstimate.of(10, (call(0, None),), None) == TrialCostEstimate(10, None, None)
