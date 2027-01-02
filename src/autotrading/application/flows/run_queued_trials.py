from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from autotrading.application.flows.ports import FlowTenantsPort, TrialRepositoryPort
from autotrading.domain.tenancy.tenant_id import TenantId


@dataclass(frozen=True, slots=True)
class TrialQueueOfTenant:
    """The trials of one tenant and the run of one of them, on adapters bound to it."""

    trials: TrialRepositoryPort
    run: Callable[[UUID], None]


class RunQueuedTrialsUseCase:
    """One round of the queue: the oldest trial waiting of every tenant, one at a time, so each user runs one trial at
    once and the cycles of the flows stay on their own threads (ADR coda-delle-prove-nel-worker).
    """

    def __init__(self, tenants: FlowTenantsPort, queue_of: Callable[[TenantId], TrialQueueOfTenant]) -> None:
        self._tenants = tenants
        self._queue_of = queue_of

    def execute(self) -> None:
        for tenant in self._tenants.tenant_ids():
            queue = self._queue_of(tenant)
            trial = queue.trials.next_queued()
            if trial is not None:
                queue.run(trial.id.value)
