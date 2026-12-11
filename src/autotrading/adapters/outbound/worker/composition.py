from collections.abc import Callable

import httpx

from autotrading.adapters.configuration.source import ConfigurationSource
from autotrading.adapters.outbound.worker.account_activity import WorkerAccountActivityAdapter
from autotrading.adapters.outbound.worker.account_state import WorkerAccountStateAdapter
from autotrading.adapters.outbound.worker.bot_identity import WorkerBotIdentityAdapter
from autotrading.adapters.outbound.worker.configuration import _settings_of
from autotrading.adapters.outbound.worker.email_test import WorkerEmailTestAdapter
from autotrading.adapters.outbound.worker.ledger_recording import WorkerLedgerRecordingAdapter
from autotrading.adapters.outbound.worker.model_catalog import GATEWAY_NAME, WorkerModelCatalogAdapter
from autotrading.adapters.outbound.worker.notifications import WorkerNotificationAdapter
from autotrading.adapters.outbound.worker.on_demand_cycle import WorkerOnDemandCycleAdapter
from autotrading.adapters.outbound.worker.position_closing import WorkerPositionClosingAdapter
from autotrading.adapters.outbound.worker.source_trial import WorkerSourceTrialAdapter
from autotrading.adapters.outbound.worker.verification import WorkerVerificationAdapter
from autotrading.adapters.outbound.worker.waiting_orders import WorkerWaitingOrdersAdapter
from autotrading.domain.tenancy.tenant_id import TenantId

type WorkerAdaptersOfTenant = tuple[
    WorkerBotIdentityAdapter,
    WorkerAccountStateAdapter,
    WorkerAccountActivityAdapter,
    WorkerPositionClosingAdapter,
    WorkerVerificationAdapter,
    WorkerNotificationAdapter,
    WorkerLedgerRecordingAdapter,
    WorkerOnDemandCycleAdapter,
    WorkerEmailTestAdapter,
    WorkerSourceTrialAdapter,
    WorkerWaitingOrdersAdapter,
]


def worker_adapters(
    source: ConfigurationSource, transport: httpx.BaseTransport | None = None
) -> Callable[[TenantId], WorkerAdaptersOfTenant]:
    """One client for the installation; for each request, the adapters bound to its tenant (ADR 0021)."""
    settings = _settings_of(source)
    client = httpx.Client(base_url=settings.url, timeout=settings.timeout_seconds, transport=transport)
    # One per installation: the start link is the same for every tenant.
    start_link = WorkerBotIdentityAdapter(client, settings.token)

    def adapters_of(tenant_id: TenantId) -> WorkerAdaptersOfTenant:
        return (
            start_link,
            WorkerAccountStateAdapter(client, settings.token, tenant_id),
            WorkerAccountActivityAdapter(client, settings.token, tenant_id),
            WorkerPositionClosingAdapter(client, settings.token, tenant_id),
            WorkerVerificationAdapter(client, settings.token, tenant_id),
            WorkerNotificationAdapter(client, settings.token, tenant_id),
            WorkerLedgerRecordingAdapter(client, settings.token, tenant_id),
            WorkerOnDemandCycleAdapter(client, settings.token, tenant_id),
            WorkerEmailTestAdapter(client, settings.token, tenant_id),
            WorkerSourceTrialAdapter(client, settings.token, tenant_id),
            WorkerWaitingOrdersAdapter(client, settings.token, tenant_id),
        )

    return adapters_of


def worker_model_catalog_adapters(
    source: ConfigurationSource, transport: httpx.BaseTransport | None = None
) -> dict[str, WorkerModelCatalogAdapter]:
    """The catalog of the gateway that only the worker holds, by the name of that gateway (ADR 0149)."""
    settings = _settings_of(source)
    client = httpx.Client(base_url=settings.url, timeout=settings.timeout_seconds, transport=transport)
    return {GATEWAY_NAME: WorkerModelCatalogAdapter(client, settings.token)}
