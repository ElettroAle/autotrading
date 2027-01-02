"""What the model calls of a trial should cost (R4.2.1)."""

from decimal import Decimal

from autotrading.domain.flows.trial_cost import FROM_CATALOG_PRICES, FROM_LATEST_CALLS, TrialCostEstimate


def test_a_classic_strategy_calls_no_model() -> None:
    assert TrialCostEstimate.without_model() == TrialCostEstimate(0, Decimal(0), None)


def test_the_latest_twenty_calls_of_the_flow_make_the_mean() -> None:
    latest = [Decimal(100), *[Decimal("0.01")] * 10, *[Decimal("0.03")] * 10]

    estimate = TrialCostEstimate.of(48, latest, Decimal(5))

    assert estimate == TrialCostEstimate(48, Decimal("0.96"), FROM_LATEST_CALLS)


def test_without_calls_a_typical_request_is_priced_by_the_catalog() -> None:
    assert TrialCostEstimate.of(10, (), Decimal("0.5")) == TrialCostEstimate(10, Decimal(5), FROM_CATALOG_PRICES)


def test_without_calls_nor_prices_the_cost_is_unknown() -> None:
    assert TrialCostEstimate.of(10, (), None) == TrialCostEstimate(10, None, None)
