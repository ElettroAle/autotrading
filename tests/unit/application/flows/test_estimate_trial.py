"""What a trial would do before it is confirmed: a classic strategy costs no model (R4.2.1)."""

from decimal import Decimal

import pytest

from autotrading.application.flows.estimate_trial import EstimateTrialUseCase
from autotrading.application.flows.plan_trial import PlanTrialCommand, PlanTrialUseCase
from autotrading.domain.flows.errors import TrialPeriodEmptyError
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.support.trial_values import SINCE, UNTIL, a_classic_flow, a_planner

TENANT = TenantId.new()


def test_the_estimate_counts_the_cycles_and_costs_no_model() -> None:
    flow = a_classic_flow(TENANT)
    use_case = EstimateTrialUseCase(PlanTrialUseCase(a_planner(TENANT, flow)))

    estimate = use_case.execute(PlanTrialCommand(flow.id.value, SINCE, UNTIL))

    assert (estimate.trial.cycles_total, estimate.model_cost_usd) == (48, Decimal(0))


def test_what_the_plan_refuses_is_not_estimated() -> None:
    flow = a_classic_flow(TENANT)
    use_case = EstimateTrialUseCase(PlanTrialUseCase(a_planner(TENANT, flow)))

    with pytest.raises(TrialPeriodEmptyError):
        use_case.execute(PlanTrialCommand(flow.id.value, SINCE, SINCE))
