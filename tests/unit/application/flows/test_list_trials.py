"""The trials of the tenant, the latest asked first (R4.2.1)."""

from decimal import Decimal

from autotrading.application.flows.list_trials import ListTrialsUseCase
from autotrading.domain.flows.trial import TrialStatus
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.trial_repository import InMemoryTrialRepositoryAdapter, TrialStore
from tests.support.trial_values import ASKED, HOUR, SINCE, a_step, a_trial, no_cutoffs


def test_a_tenant_without_trials_has_an_empty_list() -> None:
    assert ListTrialsUseCase(InMemoryTrialRepositoryAdapter(TrialStore(), TenantId.new()), no_cutoffs()).execute() == ()


def test_only_the_trials_of_the_tenant_are_listed_the_latest_first() -> None:
    store, tenant, stranger = TrialStore(), TenantId.new(), TenantId.new()
    trials = InMemoryTrialRepositoryAdapter(store, tenant)
    older, newer = a_trial(tenant), a_trial(tenant, requested_at=ASKED + HOUR)
    trials.add(older)
    trials.add(newer)
    InMemoryTrialRepositoryAdapter(store, stranger).add(a_trial(stranger))

    listed = ListTrialsUseCase(trials, no_cutoffs()).execute()

    assert [(each.trial, each.statistics) for each in listed] == [(newer, None), (older, None)]


def test_a_completed_trial_is_listed_with_its_figures() -> None:
    tenant = TenantId.new()
    trials = InMemoryTrialRepositoryAdapter(TrialStore(), tenant)
    trial = a_trial(tenant)
    trials.add(trial)
    trials.start(trial.id, 48, ASKED)
    trials.record(trial.id, a_step(SINCE, 1, realized="50"))
    trials.finish(trial.id, TrialStatus.COMPLETED, ASKED + HOUR, ())

    [listed] = ListTrialsUseCase(trials, no_cutoffs()).execute()

    assert listed.statistics is not None
    assert listed.statistics.return_percent == Decimal("10.00")
