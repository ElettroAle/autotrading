"""The trials of the tenant, the latest asked first (R4.2.1)."""

from autotrading.application.flows.list_trials import ListTrialsUseCase
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.trial_repository import InMemoryTrialRepositoryAdapter, TrialStore
from tests.support.trial_values import ASKED, HOUR, a_trial


def test_a_tenant_without_trials_has_an_empty_list() -> None:
    assert ListTrialsUseCase(InMemoryTrialRepositoryAdapter(TrialStore(), TenantId.new())).execute() == ()


def test_only_the_trials_of_the_tenant_are_listed_the_latest_first() -> None:
    store, tenant, stranger = TrialStore(), TenantId.new(), TenantId.new()
    trials = InMemoryTrialRepositoryAdapter(store, tenant)
    older, newer = a_trial(tenant), a_trial(tenant, requested_at=ASKED + HOUR)
    trials.add(older)
    trials.add(newer)
    InMemoryTrialRepositoryAdapter(store, stranger).add(a_trial(stranger))

    assert ListTrialsUseCase(trials).execute() == (newer, older)
