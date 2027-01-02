"""Only a trial the user confirmed and the plan accepts is queued (R4.2.1)."""

import pytest

from autotrading.application.flows.errors import TrialNotConfirmedError
from autotrading.application.flows.plan_trial import PlanTrialCommand, PlanTrialUseCase
from autotrading.application.flows.request_trial import RequestTrialCommand, RequestTrialUseCase
from autotrading.domain.flows.errors import TrialPeriodEmptyError
from autotrading.domain.flows.trial import TrialStatus
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.trial_repository import InMemoryTrialRepositoryAdapter, TrialStore
from tests.support.trial_values import SINCE, UNTIL, a_classic_flow, a_planner

TENANT = TenantId.new()


def a_request() -> tuple[RequestTrialUseCase, InMemoryTrialRepositoryAdapter, PlanTrialCommand]:
    flow = a_classic_flow(TENANT)
    trials = InMemoryTrialRepositoryAdapter(TrialStore(), TENANT)
    use_case = RequestTrialUseCase(PlanTrialUseCase(a_planner(TENANT, flow)), trials)
    return use_case, trials, PlanTrialCommand(flow.id.value, SINCE, UNTIL)


def test_a_confirmed_trial_is_queued() -> None:
    use_case, trials, plan = a_request()

    trial = use_case.execute(RequestTrialCommand(plan, confirmed=True))

    assert trial.status is TrialStatus.QUEUED
    assert trials.list() == (trial,)


def test_without_confirmation_nothing_is_queued() -> None:
    use_case, trials, plan = a_request()

    with pytest.raises(TrialNotConfirmedError):
        use_case.execute(RequestTrialCommand(plan))
    assert trials.list() == ()


def test_a_trial_the_plan_refuses_is_not_queued() -> None:
    use_case, trials, plan = a_request()
    empty = PlanTrialCommand(plan.flow_id, SINCE, SINCE)

    with pytest.raises(TrialPeriodEmptyError):
        use_case.execute(RequestTrialCommand(empty, confirmed=True))
    assert trials.list() == ()
