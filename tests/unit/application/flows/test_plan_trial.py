"""The trial a request would start, checked and not saved (R4.2.1, R4.2.2)."""

from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from autotrading.application.flows.errors import (
    FlowNotFoundError,
    TrialAssetsRequiredError,
    TrialCapitalRequiredError,
)
from autotrading.application.flows.plan_trial import PlanTrialCommand, PlanTrialUseCase
from autotrading.domain.flows.cycle_interval import CycleInterval
from autotrading.domain.flows.errors import TrialIntervalTooShortError, TrialPeriodNotPastError
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.trial import TrialStatus
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.support.flows import a_flow
from tests.support.trial_values import (
    ASKED,
    SINCE,
    UNTIL,
    a_classic_configuration,
    a_classic_flow,
    a_planner,
)

TENANT = TenantId.new()


def test_the_trial_takes_the_capital_of_the_flow_and_the_default_slippage() -> None:
    flow = a_classic_flow(TENANT)

    trial = PlanTrialUseCase(a_planner(TENANT, flow)).execute(PlanTrialCommand(flow.id.value, SINCE, UNTIL))

    assert (trial.terms.capital, trial.terms.slippage_percent) == (Decimal(500), Decimal("0.1"))
    assert (trial.tenant_id, trial.subject.flow_id, trial.subject.flow_name) == (TENANT, flow.id, "alfa")
    assert (trial.subject.version, trial.status) == (flow.configuration.version, TrialStatus.QUEUED)
    assert (trial.cycle_minutes, trial.cycles_total, trial.requested_at) == (60, 48, ASKED)


def test_the_capital_and_the_slippage_given_replace_the_defaults() -> None:
    flow = a_classic_flow(TENANT)
    command = PlanTrialCommand(flow.id.value, SINCE, UNTIL, capital=Decimal(900), slippage_percent=Decimal("0.5"))

    trial = PlanTrialUseCase(a_planner(TENANT, flow)).execute(command)

    assert (trial.terms.capital, trial.terms.slippage_percent) == (Decimal(900), Decimal("0.5"))


def test_a_draft_without_capital_asks_for_it() -> None:
    configuration = replace(a_classic_configuration(), allocated_capital=None)
    flow = a_flow(TENANT, status=FlowStatus.DRAFT, configuration=configuration)
    use_case = PlanTrialUseCase(a_planner(TENANT, flow))

    with pytest.raises(TrialCapitalRequiredError):
        use_case.execute(PlanTrialCommand(flow.id.value, SINCE, UNTIL))


def test_a_draft_without_assets_asks_for_them() -> None:
    flow = a_flow(TENANT, status=FlowStatus.DRAFT, configuration=a_classic_configuration(assets=()))
    use_case = PlanTrialUseCase(a_planner(TENANT, flow))

    with pytest.raises(TrialAssetsRequiredError):
        use_case.execute(PlanTrialCommand(flow.id.value, SINCE, UNTIL))


def test_a_period_not_past_an_interval_too_short_and_an_unknown_flow_are_refused() -> None:
    flow = a_classic_flow(TENANT, replace(a_classic_configuration(), cycle_interval=CycleInterval(30)))
    use_case = PlanTrialUseCase(a_planner(TENANT, flow))

    with pytest.raises(TrialPeriodNotPastError):
        use_case.execute(PlanTrialCommand(flow.id.value, SINCE, ASKED + timedelta(hours=1)))
    with pytest.raises(TrialIntervalTooShortError):
        use_case.execute(PlanTrialCommand(flow.id.value, SINCE, UNTIL))
    with pytest.raises(FlowNotFoundError):
        use_case.execute(PlanTrialCommand(uuid4(), SINCE, UNTIL))
