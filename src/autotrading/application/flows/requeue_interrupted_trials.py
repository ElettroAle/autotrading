from collections.abc import Callable

from autotrading.application.flows.ports import FlowTenantsPort
from autotrading.application.flows.run_queued_trials import TrialQueueOfTenant
from autotrading.domain.tenancy.tenant_id import TenantId


class RequeueInterruptedTrialsUseCase:
    """At the start of the worker a trial left running goes back in the queue and starts from the start (ADR
    coda-delle-prove-nel-worker).
    """

    def __init__(self, tenants: FlowTenantsPort, queue_of: Callable[[TenantId], TrialQueueOfTenant]) -> None:
        self._tenants = tenants
        self._queue_of = queue_of

    def execute(self) -> None:
        for tenant in self._tenants.tenant_ids():
            self._queue_of(tenant).trials.requeue_running()
