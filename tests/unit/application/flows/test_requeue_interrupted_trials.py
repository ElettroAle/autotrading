"""At the start of the worker the trials left running go back in the queue, of every tenant (ADR
coda-delle-prove-nel-worker)."""

from uuid import UUID

from autotrading.application.flows.requeue_interrupted_trials import RequeueInterruptedTrialsUseCase
from autotrading.application.flows.run_queued_trials import TrialQueueOfTenant
from autotrading.domain.flows.trial import TrialStatus
from autotrading.domain.tenancy.tenant import Tenant
from autotrading.domain.tenancy.tenant_id import TenantId
from autotrading.domain.tenancy.user_id import UserId
from tests.fakes.tenant_repository import InMemoryTenantRepositoryAdapter
from tests.fakes.trial_repository import InMemoryTrialRepositoryAdapter, TrialStore
from tests.support.trial_values import ASKED, SINCE, a_step, a_trial


def never_run(trial_id: UUID) -> None:
    raise AssertionError(trial_id)


def test_the_running_trials_of_every_tenant_start_again_from_the_start() -> None:
    store, tenants = TrialStore(), InMemoryTenantRepositoryAdapter()
    trials = []
    for user in ("anna", "bruno"):
        tenant = Tenant(TenantId.new(), UserId(user))
        tenants.add(tenant)
        repository = InMemoryTrialRepositoryAdapter(store, tenant.id)
        running, cancelled = a_trial(tenant.id), a_trial(tenant.id)
        repository.add(running)
        repository.add(cancelled)
        repository.start(running.id, 48, ASKED)
        repository.record(running.id, a_step(SINCE, 1))
        repository.cancel(cancelled.id, ASKED)
        trials.append((repository, running, cancelled))

    RequeueInterruptedTrialsUseCase(
        tenants, lambda tenant_id: TrialQueueOfTenant(InMemoryTrialRepositoryAdapter(store, tenant_id), never_run)
    ).execute()

    for repository, running, cancelled in trials:
        requeued = repository.get(running.id)
        assert (requeued.status, requeued.cycles_done, requeued.started_at) == (TrialStatus.QUEUED, 0, None)
        assert repository.cycles(running.id, 0, 50) == ()
        assert repository.get(cancelled.id).status is TrialStatus.CANCELLED
