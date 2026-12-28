"""The cycle of a flow as the worker composes it, on the ports the tests give each tenant (ADR 0042, ADR 0104).

It mirrors bootstrap.cycle_of on the fake adapters: the scenarios replace one port of a tenant at a time.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from autotrading.adapters.outbound.json.cycle_journal import JsonCycleJournalAdapter
from autotrading.adapters.outbound.process_memory.composition import process_memory_cycle_notices_adapters
from autotrading.adapters.outbound.process_memory.cycle_notices import ProcessMemoryCycleNoticesAdapter
from autotrading.adapters.outbound.threads.concurrent_calls import ThreadPoolConcurrentCallsAdapter
from autotrading.adapters.outbound.threads.parallel_reads import ThreadPoolParallelReadsAdapter
from autotrading.application.agent.ask_agent import AskAgentUseCase
from autotrading.application.agent.ask_flow_agent import AskFlowAgentUseCase
from autotrading.application.agent.compose_agent_context import ComposeAgentContextUseCase
from autotrading.application.agent.list_agent_actions import ListAgentActionsUseCase
from autotrading.application.agent.model_gateways import ModelGateways
from autotrading.application.agent.ports import PausePort, ProviderKeyOpenerPort, ProviderKeyRepositoryPort
from autotrading.application.flows.check_risk import CheckRiskUseCase
from autotrading.application.flows.compose_cycle_context import ComposeCycleContextUseCase
from autotrading.application.flows.cycle_graph import CycleGraph, CycleSteps, GraphCheckpoints
from autotrading.application.flows.decide_cycle import DecideCycleUseCase
from autotrading.application.flows.end_cycle_flow import EndCycleFlowUseCase
from autotrading.application.flows.guard_flow_loss import GuardFlowLossUseCase
from autotrading.application.flows.notify_cycle_failure import NotifyCycleFailureUseCase
from autotrading.application.flows.open_after_closes import OpenAfterClosesUseCase
from autotrading.application.flows.pause_affected_flows import PauseAffectedFlowsUseCase
from autotrading.application.flows.pause_after_consecutive_failures import PauseAfterConsecutiveFailuresUseCase
from autotrading.application.flows.pause_flows_on_expired_keys import PauseFlowsOnExpiredKeysUseCase
from autotrading.application.flows.ports import (
    AutomaticPausePort,
    ClockPort,
    ClosedPositionRepositoryPort,
    ConsecutiveFailuresPort,
    CycleContext,
    CycleDecisions,
    CycleRepositoryPort,
    ExchangeLimitsPort,
    FlowKeysPort,
    FlowLockPort,
    FlowOpeningsPort,
    FlowRepositoryPort,
    FlowWaitingOrdersCancellationPort,
    LossReferencesPort,
    OpeningBlockedNoticePort,
    OpeningReducedNoticePort,
    OpeningsSuspendedNoticePort,
    OpeningsSuspensionPort,
    PastDecisionsPort,
    PlannedFlowsPort,
    StrategyContext,
    StrategyDecisions,
)
from autotrading.application.flows.read_cycle_flow import ReadCycleFlowUseCase
from autotrading.application.flows.read_cycle_source import ReadCycleSourceUseCase
from autotrading.application.flows.read_flow_activity import ReadFlowActivityUseCase
from autotrading.application.flows.record_account_executions import RecordAccountExecutionsUseCase
from autotrading.application.flows.record_cycle_equity import RecordCycleEquityUseCase
from autotrading.application.flows.remembered_decisions import MemoryReadings
from autotrading.application.flows.review_cycle_risk import ReviewCycleRiskUseCase
from autotrading.application.flows.run_cycle import CycleGuards, RunCycleUseCase
from autotrading.application.flows.send_cycle_orders import SendCycleOrdersUseCase
from autotrading.application.flows.start_cycle_flow import StartCycleFlowUseCase
from autotrading.application.flows.transient_retry import TransientRetry
from autotrading.application.notifications.notify import NotifyUseCase
from autotrading.application.notifications.notify_flow_paused import NotifyFlowPausedUseCase
from autotrading.application.orders.follow_flow_orders import FollowFlowOrdersUseCase
from autotrading.application.sources.aggregate_cycle_sources import AggregateCycleSourcesUseCase
from autotrading.application.sources.collect_cycle_source import CollectCycleSourceUseCase, SourceCredentialServices
from autotrading.application.sources.list_sources import SourceSystems
from autotrading.application.sources.ports import (
    ForecastRepositoryPort,
    SampleRepositoryPort,
    SourceCredentialsRejectionNoticePort,
    SourceCredentialsRepositoryPort,
    SourceSecretsOpenerPort,
)
from autotrading.application.sources.record_actual_prices import RecordActualPricesCommand
from autotrading.application.sources.record_actual_prices_of_tenants import RecordActualPricesOfTenantsUseCase
from autotrading.domain.flows.cycle_flow import CycleFlow
from autotrading.domain.flows.cycle_order import CycleOrder
from autotrading.domain.flows.source_data import SourceData
from autotrading.domain.tenancy.tenant_id import TenantId


@dataclass(frozen=True, slots=True)
class TenantCyclePorts:
    """The adapters a cycle uses, bound to the tenant of its flow."""

    flows: FlowRepositoryPort
    pause: AutomaticPausePort
    waiting_orders: FlowWaitingOrdersCancellationPort
    start_cycle: StartCycleFlowUseCase
    end_cycle: EndCycleFlowUseCase
    record_executions: RecordAccountExecutionsUseCase
    read_cycle_flow: ReadCycleFlowUseCase
    provider_keys: ProviderKeyRepositoryPort
    forecasts: ForecastRepositoryPort
    samples: SampleRepositoryPort
    source_credentials: SourceCredentialsRepositoryPort
    source_credentials_rejected_notice: SourceCredentialsRejectionNoticePort
    send_orders: SendCycleOrdersUseCase
    openings: FlowOpeningsPort
    closed_positions: ClosedPositionRepositoryPort
    follow_flow_orders: FollowFlowOrdersUseCase
    flow_paused_notice: NotifyFlowPausedUseCase
    cycle_failure: NotifyCycleFailureUseCase
    notify: NotifyUseCase
    settlement_currency: str
    checkpoints: GraphCheckpoints
    equity: RecordCycleEquityUseCase
    consecutive_failures: ConsecutiveFailuresPort
    openings_suspensions: OpeningsSuspensionPort
    loss_references: LossReferencesPort
    openings_suspended_notice: OpeningsSuspendedNoticePort
    opening_reduced_notice: OpeningReducedNoticePort
    opening_blocked_notice: OpeningBlockedNoticePort
    flow_keys: FlowKeysPort
    past_decisions: PastDecisionsPort


@dataclass(frozen=True, slots=True)
class CycleServices:
    """What every cycle shares, whatever the tenant: the clock, the models, the sources, the exchanges."""

    clock: ClockPort
    model_gateways: ModelGateways
    provider_key_opener: ProviderKeyOpenerPort
    pause: PausePort
    sources: SourceSystems
    source_secrets_opener: SourceSecretsOpenerPort
    exchange_limits: Mapping[str, ExchangeLimitsPort]
    environment: str


type SourcesData = tuple[SourceData, ...]


type WorkerCycle = RunCycleUseCase[
    CycleFlow, SourcesData, CycleContext | StrategyContext, CycleDecisions | StrategyDecisions, CycleOrder, object
]
# The ports of a tenant, their notices held by those of the cycle, or told at once outside any cycle.
type CyclePortsOf = Callable[[TenantId, ProcessMemoryCycleNoticesAdapter | None], TenantCyclePorts]


def run_cycle_for(
    ports_of: CyclePortsOf,
    services: CycleServices,
    cycles_of: Callable[[TenantId], CycleRepositoryPort],
    lock: FlowLockPort,
    tenant_id: TenantId,
) -> WorkerCycle:
    """The cycle of a flow of the tenant, every node on the adapters of that tenant (ADR 0042, ADR 0104); its notices
    leave once it recorded its state (ADR notifiche-del-ciclo-dopo-lo-stato-registrato)."""
    notices = process_memory_cycle_notices_adapters()
    ports = ports_of(tenant_id, notices)
    retry = TransientRetry(services.pause, services.clock)
    check_risk = CheckRiskUseCase(services.exchange_limits)
    loss_guard = GuardFlowLossUseCase(
        ports.openings_suspensions,
        ports.loss_references,
        ports.openings_suspended_notice,
        services.clock,
        ports.waiting_orders,
    )
    steps = CycleSteps(
        start=ports.start_cycle,
        sources=ReadCycleSourceUseCase(
            CollectCycleSourceUseCase(
                services.sources,
                ports.forecasts,
                ports.samples,
                SourceCredentialServices(
                    ports.source_credentials, services.source_secrets_opener, ports.source_credentials_rejected_notice
                ),
                ThreadPoolParallelReadsAdapter(),
            ),
            services.clock,
        ),
        calls=ThreadPoolConcurrentCallsAdapter(),
        context=ComposeCycleContextUseCase(
            ComposeAgentContextUseCase(),
            ListAgentActionsUseCase(),
            AggregateCycleSourcesUseCase(),
            services.clock,
            MemoryReadings(ports.past_decisions, ports.closed_positions),
        ),
        agent=DecideCycleUseCase(
            AskFlowAgentUseCase(
                ComposeAgentContextUseCase(),
                AskAgentUseCase(
                    services.model_gateways, ports.provider_keys, services.provider_key_opener, services.pause
                ),
            )
        ),
        risk=ReviewCycleRiskUseCase(check_risk, loss_guard, ports.opening_reduced_notice, ports.opening_blocked_notice),
        orders=ports.send_orders,
        openings_after_closes=OpenAfterClosesUseCase(
            ports.record_executions,
            ports.read_cycle_flow,
            check_risk,
            loss_guard,
            ports.opening_reduced_notice,
            ports.opening_blocked_notice,
            ports.send_orders,
            retry,
        ),
        end=ports.end_cycle,
        journal=JsonCycleJournalAdapter(services.environment),
    )
    cycles = cycles_of(tenant_id)
    pause = PauseAffectedFlowsUseCase(ports.flows, ports.pause, ports.flow_paused_notice)
    guards = CycleGuards(
        cycles=cycles,
        lock=lock,
        pause=pause,
        clock=services.clock,
        failures=ports.cycle_failure,
        activity=ReadFlowActivityUseCase(ports.flows),
        consecutive_failures=PauseAfterConsecutiveFailuresUseCase(ports.flows, ports.consecutive_failures, pause),
        expired_keys=PauseFlowsOnExpiredKeysUseCase(ports.flow_keys, ports.flows, pause, services.clock),
    )
    return RunCycleUseCase(CycleGraph(steps, cycles, ports.checkpoints, retry), guards, ports.equity, notices)


def record_actual_prices(planned: PlannedFlowsPort, ports_of: CyclePortsOf, services: CycleServices) -> None:
    """The actual price beside every expired forecast of the tenants the worker plans for (R1.3.5)."""
    record = RecordActualPricesOfTenantsUseCase(
        services.sources.prices, planned.tenants, lambda tenant_id: ports_of(tenant_id, None).forecasts
    )
    record.execute(RecordActualPricesCommand(services.clock.now()))
