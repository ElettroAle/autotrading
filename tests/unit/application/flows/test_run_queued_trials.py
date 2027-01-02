"""One round of the queue runs the oldest trial waiting of every tenant (ADR coda-delle-prove-nel-worker)."""

from uuid import UUID

from autotrading.application.flows.run_queued_trials import RunQueuedTrialsUseCase, TrialQueueOfTenant
from autotrading.domain.tenancy.tenant import Tenant
from autotrading.domain.tenancy.tenant_id import TenantId
from autotrading.domain.tenancy.user_id import UserId
from tests.fakes.tenant_repository import InMemoryTenantRepositoryAdapter
from tests.fakes.trial_repository import InMemoryTrialRepositoryAdapter, TrialStore
from tests.support.trial_values import ASKED, HOUR, a_trial


def a_tenant(tenants: InMemoryTenantRepositoryAdapter, user: str) -> TenantId:
    tenant = Tenant(TenantId.new(), UserId(user))
    tenants.add(tenant)
    return tenant.id


def test_each_tenant_has_its_oldest_waiting_trial_run_and_one_without_trials_none() -> None:
    store, tenants, run = TrialStore(), InMemoryTenantRepositoryAdapter(), list[tuple[TenantId, UUID]]()
    anna, _idle, bruno = (a_tenant(tenants, user) for user in ("anna", "carla", "bruno"))
    oldest, newer = a_trial(anna), a_trial(anna, requested_at=ASKED + HOUR)
    other = a_trial(bruno)
    for trial in (newer, oldest, other):
        InMemoryTrialRepositoryAdapter(store, trial.tenant_id).add(trial)

    def queue_of(tenant_id: TenantId) -> TrialQueueOfTenant:
        repository = InMemoryTrialRepositoryAdapter(store, tenant_id)
        return TrialQueueOfTenant(repository, lambda trial_id: run.append((tenant_id, trial_id)))

    RunQueuedTrialsUseCase(tenants, queue_of).execute()

    assert run == [(anna, oldest.id.value), (bruno, other.id.value)]
