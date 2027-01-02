"""What a trial would do before it is confirmed: its calls to the model, their expected cost and the cutoff of the
model; a classic strategy costs no model (R4.2.1, R4.2.5).
"""

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

import pytest

from autotrading.application.flows.estimate_trial import EstimateTrialUseCase, TrialEstimateSources
from autotrading.application.flows.find_model import FindModelUseCase
from autotrading.application.flows.plan_trial import PlanTrialCommand, PlanTrialUseCase
from autotrading.domain.agent.model_catalog import ModelCatalog
from autotrading.domain.agent.model_definition import ModelDefinition
from autotrading.domain.agent.model_usage import ModelPrices
from autotrading.domain.flows.call_cost import CallCost
from autotrading.domain.flows.cycle_interval import CycleInterval
from autotrading.domain.flows.cycle_record import CycleOutcome, CycleRecord
from autotrading.domain.flows.errors import TrialPeriodEmptyError
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.model_cutoff import NO_NOTICE
from autotrading.domain.flows.strategy_kind import StrategyKind
from autotrading.domain.flows.trial import TrialChanges
from autotrading.domain.flows.trial_cost import FROM_CATALOG_PRICES, FROM_LATEST_CALLS, TrialCostEstimate
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.cycles import InMemoryCycleHistoryAdapter, InMemoryCycleRepositoryAdapter
from tests.fakes.flow_repository import FlowStore, InMemoryFlowRepositoryAdapter
from tests.fakes.model_catalog import InMemoryModelCatalogAdapter
from tests.fakes.model_cutoff_repository import InMemoryModelCutoffRepositoryAdapter
from tests.support.flows import ANTHROPIC_MODEL, OPENROUTER_MODEL, TEMPERATURE, a_configuration, a_flow
from tests.support.trial_values import SINCE, UNTIL, a_classic_flow, a_planner

TENANT = TenantId.new()
HOUR = timedelta(hours=1)
PRICES = ModelPrices(Decimal("0.5"), Decimal("1.5"))
CATALOG = ModelCatalog(
    (
        ModelDefinition(OPENROUTER_MODEL, (TEMPERATURE,), PRICES),
        ModelDefinition(ANTHROPIC_MODEL, (TEMPERATURE,)),
    )
)


class Estimates:
    def __init__(self, flow: Flow) -> None:
        self.flow = flow
        self.cycles = InMemoryCycleRepositoryAdapter()
        self.cutoffs = InMemoryModelCutoffRepositoryAdapter({}, TENANT)
        flows = FlowStore()
        InMemoryFlowRepositoryAdapter(flows, TENANT).add(flow)
        sources = TrialEstimateSources(
            InMemoryFlowRepositoryAdapter(flows, TENANT),
            InMemoryCycleHistoryAdapter(self.cycles, flows, TENANT),
            FindModelUseCase({"models": InMemoryModelCatalogAdapter(CATALOG)}),
            self.cutoffs,
        )
        self.use_case = EstimateTrialUseCase(PlanTrialUseCase(a_planner(TENANT, flow)), sources)

    def command(self, **changes: str) -> PlanTrialCommand:
        return PlanTrialCommand(self.flow.id.value, SINCE, UNTIL, TrialChanges(**changes))  # type: ignore[arg-type]  # the texts of a change


def a_discretionary_flow() -> Flow:
    configuration = replace(
        a_configuration(), strategy_kind=StrategyKind.DISCRETIONARY, cycle_interval=CycleInterval(60)
    )
    return a_flow(TENANT, configuration=configuration)


def test_the_estimate_of_a_classic_strategy_counts_the_cycles_and_costs_no_model() -> None:
    estimates = Estimates(a_classic_flow(TENANT))

    estimate = estimates.use_case.execute(estimates.command())

    assert (estimate.trial.cycles_total, estimate.cost, estimate.cutoff, estimate.notice) == (
        48,
        TrialCostEstimate.without_model(),
        None,
        NO_NOTICE,
    )
    assert (estimate.cutoff_day, estimate.cutoff_origin) == (None, None)


def test_a_flow_that_never_called_the_model_is_priced_by_the_catalog() -> None:
    estimates = Estimates(a_discretionary_flow())

    estimate = estimates.use_case.execute(estimates.command())

    assert estimate.cost == TrialCostEstimate(48, Decimal("0.264"), FROM_CATALOG_PRICES)


def test_the_calls_of_the_flow_make_the_cost_when_it_made_some() -> None:
    estimates = Estimates(a_discretionary_flow())
    for index, cost in enumerate(("0.01", "0.03")):
        call = CallCost(10, 10, Decimal(cost))
        flow_id = estimates.flow.id.value
        estimates.cycles.record(CycleRecord(flow_id, SINCE + index * HOUR, CycleOutcome.COMPLETED, cost=call))

    estimate = estimates.use_case.execute(estimates.command())

    assert estimate.cost == TrialCostEstimate(48, Decimal("0.96"), FROM_LATEST_CALLS)


def test_another_model_is_priced_by_the_catalog_and_without_prices_its_cost_is_unknown() -> None:
    estimates = Estimates(a_discretionary_flow())
    call = CallCost(10, 10, Decimal("0.01"))
    estimates.cycles.record(CycleRecord(estimates.flow.id.value, SINCE, CycleOutcome.COMPLETED, cost=call))

    estimate = estimates.use_case.execute(estimates.command(model=ANTHROPIC_MODEL))

    assert estimate.cost == TrialCostEstimate(48, None, None)


def test_the_cutoff_the_user_declared_marks_a_period_that_starts_before_it() -> None:
    estimates = Estimates(a_discretionary_flow())
    estimates.cutoffs.declare(OPENROUTER_MODEL, date(2027, 1, 1))

    estimate = estimates.use_case.execute(estimates.command())

    assert (estimate.cutoff_day, estimate.cutoff_origin) == (date(2027, 1, 1), "utente")
    assert estimate.notice.potentially_tainted


def test_what_the_plan_refuses_is_not_estimated() -> None:
    flow = a_classic_flow(TENANT)
    estimates = Estimates(flow)

    with pytest.raises(TrialPeriodEmptyError):
        estimates.use_case.execute(PlanTrialCommand(flow.id.value, SINCE, SINCE))
