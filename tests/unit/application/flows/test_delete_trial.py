"""A trial is deleted with what it simulated, only by its tenant (R4.2.1)."""

import pytest

from autotrading.application.flows.delete_trial import DeleteTrialUseCase
from autotrading.application.flows.errors import TrialNotFoundError
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.trial_repository import InMemoryTrialRepositoryAdapter, TrialStore
from tests.support.trial_values import a_trial


def test_a_deleted_trial_is_no_longer_found() -> None:
    tenant = TenantId.new()
    trials = InMemoryTrialRepositoryAdapter(TrialStore(), tenant)
    trial, other = a_trial(tenant), a_trial(tenant)
    trials.add(trial)
    trials.add(other)

    DeleteTrialUseCase(trials).execute(trial.id.value)

    assert trials.list() == (other,)
    with pytest.raises(TrialNotFoundError):
        DeleteTrialUseCase(trials).execute(trial.id.value)


def test_the_trial_of_another_tenant_is_not_found_and_stays() -> None:
    store, owner = TrialStore(), TenantId.new()
    trial = a_trial(owner)
    InMemoryTrialRepositoryAdapter(store, owner).add(trial)

    with pytest.raises(TrialNotFoundError):
        DeleteTrialUseCase(InMemoryTrialRepositoryAdapter(store, TenantId.new())).execute(trial.id.value)
    assert InMemoryTrialRepositoryAdapter(store, owner).get(trial.id) == trial
