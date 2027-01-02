from collections.abc import Callable, Mapping
from dataclasses import replace
from functools import partial

from autotrading.adapters.configuration.source import PROCESS_ENVIRONMENT, ConfigurationSource
from autotrading.adapters.inbound.api.app import ApiApplication
from autotrading.adapters.inbound.api.composition import (
    api_adapters,
    api_agent_message_limit_adapters,
    worker_api_adapters,
)
from autotrading.adapters.inbound.api.tenant_use_cases import TenantPorts, TenantUseCases
from autotrading.adapters.inbound.api.worker import (
    BotPolling,
    CyclePolling,
    OutboxProcessing,
    ScheduledChecks,
    TrialPolling,
    WorkerAnswers,
    WorkerLoops,
    WorkerUseCases,
    bot_polling,
)
from autotrading.adapters.inbound.mcp.composition import mcp_adapters
from autotrading.adapters.inbound.mcp.server import McpApplication
from autotrading.adapters.inbound.mcp.use_cases import McpUseCases
from autotrading.adapters.outbound.alternative_me.composition import alternative_me_adapters
from autotrading.adapters.outbound.apscheduler.composition import (
    apscheduler_adapters,
    apscheduler_daily_check_adapters,
    apscheduler_periodic_check_adapters,
)
from autotrading.adapters.outbound.arkham.composition import arkham_adapters
from autotrading.adapters.outbound.binance.composition import binance_adapters
from autotrading.adapters.outbound.coinmarketcap.composition import coinmarketcap_adapters
from autotrading.adapters.outbound.dashboard.composition import dashboard_adapters
from autotrading.adapters.outbound.forecaster.composition import forecaster_adapters
from autotrading.adapters.outbound.grafana_cloud.composition import grafana_cloud_telemetry_adapters
from autotrading.adapters.outbound.hyperliquid.activity import HyperliquidAccountActivityAdapter
from autotrading.adapters.outbound.hyperliquid.composition import (
    HyperliquidAdaptersOfInstallation,
    hyperliquid_adapters,
    hyperliquid_slippage_adapters,
)
from autotrading.adapters.outbound.hyperliquid.exchange import MARGIN_CURRENCY as HYPERLIQUID_SETTLEMENT_CURRENCY
from autotrading.adapters.outbound.hyperliquid.exchange import HyperliquidExchangeAdapter
from autotrading.adapters.outbound.hyperliquid.executions import HyperliquidAccountExecutionsAdapter
from autotrading.adapters.outbound.hyperliquid.markets import HyperliquidMarketsAdapter
from autotrading.adapters.outbound.hyperliquid.orders import BASE_TAKER_FEE_RATE as HYPERLIQUID_TAKER_FEE_RATE
from autotrading.adapters.outbound.json.cycle_journal import JsonCycleJournalAdapter
from autotrading.adapters.outbound.libsodium.composition import (
    SealersOfTenant,
    libsodium_opening_adapters,
    libsodium_sealing_adapters,
)
from autotrading.adapters.outbound.libsodium.mail_password_opener import SodiumMailPasswordOpenerAdapter
from autotrading.adapters.outbound.libsodium.opener import (
    SodiumCredentialOpenerAdapter,
)
from autotrading.adapters.outbound.libsodium.provider_key_opener import SodiumProviderKeyOpenerAdapter
from autotrading.adapters.outbound.libsodium.source_secrets_opener import SodiumSourceSecretsOpenerAdapter
from autotrading.adapters.outbound.litellm.composition import litellm_adapters
from autotrading.adapters.outbound.litellm.model_catalog import LiteLlmModelCatalogAdapter
from autotrading.adapters.outbound.litellm.model_gateway import LiteLlmModelGatewayAdapter
from autotrading.adapters.outbound.lunarcrush.composition import lunarcrush_adapters
from autotrading.adapters.outbound.oidc.composition import oidc_adapters
from autotrading.adapters.outbound.openrouter.composition import openrouter_adapters
from autotrading.adapters.outbound.openrouter.model_catalog import OpenRouterModelCatalogAdapter
from autotrading.adapters.outbound.openrouter.model_gateway import OpenRouterModelGatewayAdapter
from autotrading.adapters.outbound.process_memory.composition import (
    RememberedAccountActivity,
    process_memory_adapters,
    process_memory_cycle_notices_adapters,
    process_memory_market_data_adapters,
    process_memory_sentiment_history_adapters,
    process_memory_trial_exchange_adapters,
    process_memory_trial_forecast_adapters,
    process_memory_trial_market_data_adapters,
    process_memory_trial_silence_adapters,
)
from autotrading.adapters.outbound.process_memory.cycle_notices import (
    ProcessMemoryOpeningBlockedNoticeAdapter,
    ProcessMemoryOpeningReducedNoticeAdapter,
    ProcessMemoryOpeningsSuspendedNoticeAdapter,
    ProcessMemoryOrderRejectedNoticeAdapter,
    ProcessMemoryPositionClosedNoticeAdapter,
    ProcessMemoryPositionOpenedNoticeAdapter,
)
from autotrading.adapters.outbound.rss.composition import rss_adapters
from autotrading.adapters.outbound.smtp.composition import smtp_adapters
from autotrading.adapters.outbound.sqlalchemy.account_reconciliation_locks import (
    SqlAlchemyAccountReconciliationLockAdapter,
)
from autotrading.adapters.outbound.sqlalchemy.account_repository import SqlAlchemyAccountRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.alert_repository import SqlAlchemyAlertRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.asset_orders_locks import SqlAlchemyAssetOrdersLockAdapter
from autotrading.adapters.outbound.sqlalchemy.automatic_pause import SqlAlchemyAutomaticPauseAdapter
from autotrading.adapters.outbound.sqlalchemy.channel_preferences_repository import (
    SqlAlchemyChannelPreferencesRepositoryAdapter,
)
from autotrading.adapters.outbound.sqlalchemy.closed_position_repository import (
    SqlAlchemyClosedPositionRepositoryAdapter,
)
from autotrading.adapters.outbound.sqlalchemy.composition import (
    SimulatedExchangeOfTenant,
    SqlAlchemyEngine,
    sqlalchemy_adapters,
    sqlalchemy_simulated_exchange_adapters,
    sqlalchemy_simulation_adapters,
)
from autotrading.adapters.outbound.sqlalchemy.cycle_checkpoints import SqlAlchemyCycleCheckpointsAdapter
from autotrading.adapters.outbound.sqlalchemy.cycle_repository import SqlAlchemyCycleRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.emergency_closing_log import SqlAlchemyEmergencyClosingLogAdapter
from autotrading.adapters.outbound.sqlalchemy.equity_reading_repository import (
    SqlAlchemyEquityReadingRepositoryAdapter,
)
from autotrading.adapters.outbound.sqlalchemy.equity_snapshot_repository import (
    SqlAlchemyEquitySnapshotRepositoryAdapter,
)
from autotrading.adapters.outbound.sqlalchemy.exit_plan_repository import SqlAlchemyExitPlanRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.flow_history import SqlAlchemyFlowHistoryAdapter
from autotrading.adapters.outbound.sqlalchemy.flow_ledger import SqlAlchemyFlowLedgerAdapter
from autotrading.adapters.outbound.sqlalchemy.flow_openings import SqlAlchemyFlowOpeningsAdapter
from autotrading.adapters.outbound.sqlalchemy.flow_operations import SqlAlchemyFlowOperationsAdapter
from autotrading.adapters.outbound.sqlalchemy.flow_protection_levels import SqlAlchemyFlowProtectionLevelsAdapter
from autotrading.adapters.outbound.sqlalchemy.flow_repository import SqlAlchemyFlowRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.flow_status import SqlAlchemyFlowStatusAdapter
from autotrading.adapters.outbound.sqlalchemy.flow_timing import SqlAlchemyFlowTimingAdapter
from autotrading.adapters.outbound.sqlalchemy.flow_universes import SqlAlchemyFlowUniverseRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.flow_waiting_orders import SqlAlchemyFlowWaitingOrdersAdapter
from autotrading.adapters.outbound.sqlalchemy.forecast_repository import SqlAlchemyForecastRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.key_expiries import (
    SqlAlchemyKeyExpiriesAdapter,
    SqlAlchemyKeyExpiryNoticeRepositoryAdapter,
)
from autotrading.adapters.outbound.sqlalchemy.link_code_repository import (
    SqlAlchemyLinkCodeLookupAdapter,
    SqlAlchemyLinkCodeRepositoryAdapter,
)
from autotrading.adapters.outbound.sqlalchemy.linked_chat_repository import (
    SqlAlchemyLinkedChatLookupAdapter,
    SqlAlchemyLinkedChatRepositoryAdapter,
)
from autotrading.adapters.outbound.sqlalchemy.mail_server_repository import SqlAlchemyMailServerRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.model_cutoff_repository import SqlAlchemyModelCutoffRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.notification_email_repository import (
    SqlAlchemyNotificationEmailRepositoryAdapter,
)
from autotrading.adapters.outbound.sqlalchemy.notification_inbox import SqlAlchemyNotificationInboxAdapter
from autotrading.adapters.outbound.sqlalchemy.notified_flows import SqlAlchemyNotifiedFlowsAdapter
from autotrading.adapters.outbound.sqlalchemy.openings_suspension import SqlAlchemyOpeningsSuspensionAdapter
from autotrading.adapters.outbound.sqlalchemy.order_repository import SqlAlchemyOrderRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.outbox import SqlAlchemyOutboxAdapter
from autotrading.adapters.outbound.sqlalchemy.past_decisions import SqlAlchemyPastDecisionsAdapter
from autotrading.adapters.outbound.sqlalchemy.platform_orders import SqlAlchemyPlatformOrdersAdapter
from autotrading.adapters.outbound.sqlalchemy.protection_repository import SqlAlchemyProtectionRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.provider_key_repository import SqlAlchemyProviderKeyRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.reconciliation_repository import SqlAlchemyReconciliationRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.running_cycle import SqlAlchemyRunningCycleAdapter
from autotrading.adapters.outbound.sqlalchemy.sample_repository import SqlAlchemySampleRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.scheduling import (
    SqlAlchemyFlowLockAdapter,
    SqlAlchemyScheduledFlowsAdapter,
)
from autotrading.adapters.outbound.sqlalchemy.simulated_exchange import SqlAlchemySimulatedExchangeAdapter
from autotrading.adapters.outbound.sqlalchemy.source_credentials_repository import (
    SqlAlchemySourceCredentialsRepositoryAdapter,
)
from autotrading.adapters.outbound.sqlalchemy.tenant_repository import SqlAlchemyTenantRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.trial_repository import SqlAlchemyTrialRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.verification_locks import SqlAlchemyRunningVerificationsAdapter
from autotrading.adapters.outbound.sqlalchemy.verification_run_repository import (
    SqlAlchemyVerificationRunRepositoryAdapter,
)
from autotrading.adapters.outbound.sqlalchemy.waiting_order_repository import SqlAlchemyWaitingOrderRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.watched_positions import SqlAlchemyWatchedPositionsAdapter
from autotrading.adapters.outbound.system_clock.composition import system_clock_adapters, system_clock_pause_adapters
from autotrading.adapters.outbound.telegram.composition import telegram_adapters
from autotrading.adapters.outbound.threads.concurrent_calls import ThreadPoolConcurrentCallsAdapter
from autotrading.adapters.outbound.threads.parallel_reads import ThreadPoolParallelReadsAdapter
from autotrading.adapters.outbound.threads.planned_flows import ThreadsPlannedFlowsAdapter
from autotrading.adapters.outbound.worker.composition import (
    WorkerAdaptersOfTenant,
    worker_adapters,
    worker_model_catalog_adapters,
)
from autotrading.adapters.outbound.worker.model_catalog import WorkerModelCatalogAdapter
from autotrading.application.accounts.read_exchange_state import ReadExchangeStateUseCase
from autotrading.application.agent.ask_agent import AskAgentUseCase
from autotrading.application.agent.ask_flow_agent import AskFlowAgentUseCase
from autotrading.application.agent.compose_agent_context import ComposeAgentContextUseCase
from autotrading.application.agent.list_agent_actions import ListAgentActionsUseCase
from autotrading.application.agent.model_gateways import ModelCatalogs, ModelGateways
from autotrading.application.agent.ports import PausePort, ProviderKeyOpenerPort, ProviderKeyRepositoryPort
from autotrading.application.agent.read_model_catalog import ReadModelCatalogUseCase
from autotrading.application.flows.check_risk import CheckRiskUseCase
from autotrading.application.flows.close_flow_positions import ClosingPorts
from autotrading.application.flows.close_offset_quotas import CloseOffsetQuotasUseCase
from autotrading.application.flows.compose_cycle_context import ComposeCycleContextUseCase
from autotrading.application.flows.configure_trial import ConfigureTrialUseCase
from autotrading.application.flows.create_flow import FlowChecks
from autotrading.application.flows.cycle_graph import CycleGraph, CycleSteps, VolatileCycleCheckpoints
from autotrading.application.flows.decide_cycle import DecideCycleUseCase
from autotrading.application.flows.end_cycle_flow import EndCycleFlowUseCase
from autotrading.application.flows.end_trial_cycle import EndTrialCycleUseCase
from autotrading.application.flows.find_model import FindModelUseCase
from autotrading.application.flows.follow_trailing_stops import (
    FollowTrailingStopsCommand,
    FollowTrailingStopsUseCase,
    StopMoves,
    WatchedPositionReadings,
)
from autotrading.application.flows.guard_flow_loss import GuardFlowLossUseCase
from autotrading.application.flows.list_flow_summaries import ListFlowSummariesUseCase
from autotrading.application.flows.list_shared_assets import ListSharedAssetsUseCase
from autotrading.application.flows.load_trial_history import LoadTrialHistoryUseCase
from autotrading.application.flows.notify_cycle_failure import NotifyCycleFailureUseCase
from autotrading.application.flows.notify_unattributable import (
    NotifyUnattributableUseCase,
    UnattributableNotices,
)
from autotrading.application.flows.open_after_closes import OpenAfterClosesUseCase
from autotrading.application.flows.pause_affected_flows import PauseAffectedFlowsUseCase
from autotrading.application.flows.pause_after_consecutive_failures import PauseAfterConsecutiveFailuresUseCase
from autotrading.application.flows.pause_flows_on_expired_keys import (
    PauseFlowsOnExpiredKeysCommand,
    PauseFlowsOnExpiredKeysUseCase,
)
from autotrading.application.flows.plan_flow_cycles import PlanFlowCyclesUseCase
from autotrading.application.flows.ports import (
    AccountRemovalPorts,
    ActivityReaderPort,
    AssetPricePort,
    CycleContext,
    CycleDecisions,
    FlowAccountPorts,
    FlowModelsPort,
    OpenPositionRecords,
    PositionClosedNoticePort,
    ReconciliationAlarmPorts,
    StrategyContext,
    StrategyDecisions,
    TrialMarketHistoryPort,
)
from autotrading.application.flows.read_account_activity import QuotaPrices, ReadAccountActivityUseCase
from autotrading.application.flows.read_account_executions import ReadAccountExecutionsUseCase
from autotrading.application.flows.read_account_transfers import ReadAccountTransfersUseCase
from autotrading.application.flows.read_asset_quotas import ReadAssetQuotasUseCase
from autotrading.application.flows.read_asset_share import ReadAssetShareUseCase
from autotrading.application.flows.read_cycle_account import ReadCycleAccountUseCase
from autotrading.application.flows.read_cycle_flow import CycleAccountReadings, ReadCycleFlowUseCase
from autotrading.application.flows.read_cycle_flow_state import ReadCycleFlowStateUseCase
from autotrading.application.flows.read_cycle_source import ReadCycleSourceUseCase
from autotrading.application.flows.read_flow_activity import ReadFlowActivityUseCase
from autotrading.application.flows.read_flow_state import (
    AccountReadings,
    ClosingReadings,
    ReadFlowStateUseCase,
)
from autotrading.application.flows.read_round_trip_cost import ReadRoundTripCostUseCase
from autotrading.application.flows.read_trial_cycle_flow import TRIAL_EXCHANGE, ReadTrialCycleFlowUseCase
from autotrading.application.flows.reconcile_account import (
    ReconcileAccountUseCase,
)
from autotrading.application.flows.reconcile_account_for_cycle import (
    AccountReconciliation,
    AccountReconciliationExclusion,
    ReconcileAccountForCycleUseCase,
)
from autotrading.application.flows.reconcile_open_accounts import (
    OpenAccountReadings,
    ReconcileOpenAccountsCommand,
    ReconcileOpenAccountsUseCase,
)
from autotrading.application.flows.record_account_executions import RecordAccountExecutionsUseCase
from autotrading.application.flows.record_cycle_equity import RecordCycleEquityUseCase
from autotrading.application.flows.record_flow_closing import RecordFlowClosingUseCase
from autotrading.application.flows.record_flow_values import RecordFlowValuesUseCase
from autotrading.application.flows.record_manual_closing import QuotaClosings, RecordManualClosingUseCase
from autotrading.application.flows.record_outside_closing import RecordOutsideClosingUseCase
from autotrading.application.flows.record_protection_closing import RecordProtectionClosingUseCase
from autotrading.application.flows.record_quota_stop_closing import RecordQuotaStopClosingUseCase
from autotrading.application.flows.refresh_flow_universe import RefreshFlowUniverseUseCase, UniversePorts
from autotrading.application.flows.refresh_trial_universe import RefreshTrialUniverseUseCase
from autotrading.application.flows.remembered_decisions import MemoryReadings
from autotrading.application.flows.requeue_interrupted_trials import RequeueInterruptedTrialsUseCase
from autotrading.application.flows.review_cycle_risk import ReviewCycleRiskUseCase
from autotrading.application.flows.run_cycle import CycleGuards, RunCycleUseCase
from autotrading.application.flows.run_cycle_on_demand import RunCycleOnDemandUseCase
from autotrading.application.flows.run_queued_trials import RunQueuedTrialsUseCase, TrialQueueOfTenant
from autotrading.application.flows.run_trial import RunTrialUseCase, TrialRunServices, TrialSetup, TrialSimulation
from autotrading.application.flows.schedule_open_account_reconciliations import (
    ScheduleOpenAccountReconciliationsUseCase,
)
from autotrading.application.flows.schedule_trailing_stop_checks import ScheduleTrailingStopChecksUseCase
from autotrading.application.flows.select_model import SelectModelUseCase
from autotrading.application.flows.select_source import SelectSourceUseCase
from autotrading.application.flows.select_strategy_sources import SelectStrategySourcesUseCase
from autotrading.application.flows.send_cycle_orders import SendCycleOrdersUseCase
from autotrading.application.flows.start_cycle_flow import StartCycleFlowUseCase
from autotrading.application.flows.start_trial_cycle import StartTrialCycleUseCase
from autotrading.application.flows.transient_retry import TransientRetry
from autotrading.application.flows.trial_world import TrialWorld
from autotrading.application.flows.universe_choice import UniverseMarkets
from autotrading.application.notifications.answer_bot_messages import AnswerBotMessagesUseCase
from autotrading.application.notifications.check_key_expiries import CheckKeyExpiriesUseCase
from autotrading.application.notifications.deliver_outbox_message import DeliverOutboxMessageUseCase
from autotrading.application.notifications.link_chat import LinkChatUseCase
from autotrading.application.notifications.notify import NotifyUseCase
from autotrading.application.notifications.notify_cycle_failed import NotifyCycleFailedUseCase
from autotrading.application.notifications.notify_flow_event import NotifyFlowEventUseCase
from autotrading.application.notifications.notify_flow_paused import NotifyFlowPausedUseCase
from autotrading.application.notifications.notify_opening_blocked import NotifyOpeningBlockedUseCase
from autotrading.application.notifications.notify_opening_reduced import NotifyOpeningReducedUseCase
from autotrading.application.notifications.notify_openings_suspended import NotifyOpeningsSuspendedUseCase
from autotrading.application.notifications.notify_order_rejected import NotifyOrderRejectedUseCase
from autotrading.application.notifications.notify_position_closed import NotifyPositionClosedUseCase
from autotrading.application.notifications.notify_position_opened import NotifyPositionOpenedUseCase
from autotrading.application.notifications.notify_reconciliation_alarm import NotifyReconciliationAlarmUseCase
from autotrading.application.notifications.notify_source_credentials_rejected import (
    NotifySourceCredentialsRejectedUseCase,
)
from autotrading.application.notifications.notify_unattributable_fill import NotifyUnattributableFillUseCase
from autotrading.application.notifications.notify_unattributable_position import (
    NotifyUnattributablePositionUseCase,
)
from autotrading.application.notifications.ports import (
    BotInboxPort,
    LinkStores,
    MailerPort,
    MailServerAccess,
    MessengerPort,
    NotificationInbox,
    NotificationLinkPort,
    NotificationRoutes,
    OutboxPort,
)
from autotrading.application.notifications.process_outbox import ProcessOutboxUseCase
from autotrading.application.notifications.schedule_key_expiry_checks import ScheduleKeyExpiryChecksUseCase
from autotrading.application.notifications.send_test_email import SendTestEmailUseCase
from autotrading.application.notifications.send_test_notification import SendTestNotificationUseCase
from autotrading.application.orders.align_quota_protections import AlignQuotaProtectionsUseCase
from autotrading.application.orders.cancel_flow_waiting_orders import CancelFlowWaitingOrdersUseCase
from autotrading.application.orders.cancel_protections import CancelProtectionsUseCase
from autotrading.application.orders.close_exchange_position import (
    CloseExchangePositionUseCase,
)
from autotrading.application.orders.close_flow_position import CloseFlowPositionUseCase
from autotrading.application.orders.close_universe_exits import CloseUniverseExitsUseCase
from autotrading.application.orders.close_verification_position import CloseVerificationPositionUseCase
from autotrading.application.orders.conclude_flow_waiting_orders import ConcludeFlowWaitingOrdersUseCase
from autotrading.application.orders.execute_cycle_orders import ExecuteCycleOrdersUseCase
from autotrading.application.orders.execute_flow_orders import ExecuteFlowOrdersUseCase, FlowOrderProtection
from autotrading.application.orders.follow_account_waiting_orders import FollowAccountWaitingOrdersUseCase
from autotrading.application.orders.follow_flow_orders import (
    FlowOrderFollowers,
    FollowFlowOrdersUseCase,
)
from autotrading.application.orders.follow_waiting_orders import (
    FollowWaitingOrdersUseCase,
    WaitingOrderActions,
    WaitingOrderGuards,
    WaitingOrderRecords,
)
from autotrading.application.orders.guard_quota_stops import (
    GuardQuotaStopsCommand,
    GuardQuotaStopsUseCase,
    QuotaStopRecords,
)
from autotrading.application.orders.move_flow_stop import MoveFlowStopUseCase
from autotrading.application.orders.open_position import OpenPositionUseCase
from autotrading.application.orders.open_trading_access import OpenTradingAccessUseCase
from autotrading.application.orders.open_verification_position import OpenVerificationPositionUseCase
from autotrading.application.orders.order_failures import FailureNames
from autotrading.application.orders.place_waiting_order import PlaceWaitingOrderUseCase
from autotrading.application.orders.ports import ExchangeConnection
from autotrading.application.orders.protect_flow_position import ProtectFlowPositionUseCase
from autotrading.application.orders.protect_open_positions import ProtectOpenPositionsUseCase
from autotrading.application.orders.read_market import ReadMarketUseCase
from autotrading.application.orders.read_minimum_value import ReadMinimumValueUseCase
from autotrading.application.orders.record_waiting_protections import RecordWaitingProtectionsUseCase
from autotrading.application.orders.settle_simulated_positions import (
    SettleSimulatedPositionsCommand,
    SettleSimulatedPositionsUseCase,
)
from autotrading.application.orders.shared_assets import SharedAssets
from autotrading.application.orders.update_flow_protection import UpdateFlowProtectionUseCase
from autotrading.application.sources.aggregate_cycle_sources import AggregateCycleSourcesUseCase
from autotrading.application.sources.collect_cycle_source import CollectCycleSourceUseCase, SourceCredentialServices
from autotrading.application.sources.collect_replay_source import CollectReplaySourceUseCase, ReplaySources
from autotrading.application.sources.list_sources import ListSourcesUseCase, SourceSystems
from autotrading.application.sources.open_source_credentials import OpenSourceCredentialsUseCase
from autotrading.application.sources.past_readers import PastSystems, past_readers_of
from autotrading.application.sources.ports import (
    PriceForecasterPort,
    RecordedSamplesPort,
    SentimentHistoryPort,
)
from autotrading.application.sources.record_actual_prices import RecordActualPricesCommand
from autotrading.application.sources.record_actual_prices_of_tenants import RecordActualPricesOfTenantsUseCase
from autotrading.application.sources.source_readers import PriceSystems
from autotrading.application.sources.try_source_adapter import TrialServices, TrySourceAdapterUseCase
from autotrading.application.tenancy.resolve_tenant import ResolveTenantUseCase
from autotrading.application.verification.errors import VerificationAccountNotFoundError, VerificationStepError
from autotrading.application.verification.ports import ProcedureOrders
from autotrading.application.verification.read_account_for_verification import ReadAccountForVerificationUseCase
from autotrading.application.verification.run_exchange_verification import (
    RunExchangeVerificationUseCase,
    VerificationReadings,
)
from autotrading.domain.flows.cycle_flow import CycleFlow
from autotrading.domain.flows.cycle_interval import DEFAULT_CYCLE_INTERVAL
from autotrading.domain.flows.cycle_order import CycleOrder
from autotrading.domain.flows.source_data import SourceData
from autotrading.domain.flows.trial_ledger import TrialLedger
from autotrading.domain.flows.trial_memory import TrialMemory
from autotrading.domain.notifications.agent_message_limit import AgentMessageLimit
from autotrading.domain.orders.simulation.simulated_execution import SimulatedExecution
from autotrading.domain.orders.slippage import Slippage
from autotrading.domain.tenancy.tenant_id import TenantId


def tenant_use_cases(
    engine: SqlAlchemyEngine,
    sealers: SealersOfTenant,
    installation: tuple[str, HyperliquidAdaptersOfInstallation, SourceSystems, SimulatedExecution, AgentMessageLimit],
    worker: tuple[Callable[[TenantId], WorkerAdaptersOfTenant], RememberedAccountActivity],
    models: tuple[ModelCatalogs, Mapping[str, FlowModelsPort]],
) -> Callable[[TenantId], TenantUseCases]:
    """Builds, for each request, the adapters bound to its tenant and the use cases on top of them.

    The readings of the accounts go through the memory of the process: in the API they serve only the dashboard (Bug
    635, ADR cache-delle-letture-del-conto-come-decorator-in-memoria).
    """
    worker_of, remembered_activity = worker
    model_catalogs, flow_models = models
    credential_sealer, provider_key_sealer, mail_password_sealer, source_secrets_sealer = sealers
    environment, hyperliquid, systems, simulation, agent_message_limit = installation
    sources = ListSourcesUseCase(systems)

    def for_tenant(tenant_id: TenantId) -> TenantUseCases:
        exchanges, markets, *_, simulated = exchanges_of_tenant(engine, simulation, hyperliquid, tenant_id)
        accounts = SqlAlchemyAccountRepositoryAdapter(engine, tenant_id)
        sealer = credential_sealer(tenant_id)
        (
            bot_identity,
            account_state,
            worker_account_activity,
            position_closing,
            verification,
            notifier,
            ledger_recording,
            on_demand_cycles,
            email_tests,
            source_trials,
            waiting_orders,
        ) = worker_of(tenant_id)
        account_activity = remembered_activity(worker_account_activity, tenant_id)
        flow_ledger = SqlAlchemyFlowLedgerAdapter(engine, tenant_id)
        provider_keys = SqlAlchemyProviderKeyRepositoryAdapter(engine, tenant_id)
        source_credentials = SqlAlchemySourceCredentialsRepositoryAdapter(engine, tenant_id)
        flows = SqlAlchemyFlowRepositoryAdapter(engine, tenant_id)
        flow_positions = CloseFlowPositionUseCase(position_closing)
        closed_positions = SqlAlchemyClosedPositionRepositoryAdapter(engine, tenant_id)
        flow_status = SqlAlchemyFlowStatusAdapter(engine, tenant_id, HYPERLIQUID_SETTLEMENT_CURRENCY)
        closing_notice = NotifyPositionClosedUseCase(
            NotifyFlowEventUseCase(notifier, flow_status),
            HYPERLIQUID_SETTLEMENT_CURRENCY,
        )
        flow_openings = SqlAlchemyFlowOpeningsAdapter(engine, tenant_id)
        exit_plans = SqlAlchemyExitPlanRepositoryAdapter(engine, tenant_id)
        closing_ports = ClosingPorts(
            SqlAlchemyRunningCycleAdapter(engine),
            flow_positions,
            flow_openings,
            closed_positions,
            closing_notice,
            exit_plans,
            waiting_orders,
        )
        history = SqlAlchemyFlowHistoryAdapter(engine, tenant_id)
        cycle_history = SqlAlchemyCycleRepositoryAdapter(engine, tenant_id)
        alerts = SqlAlchemyAlertRepositoryAdapter(engine, tenant_id)
        ports = TenantPorts(
            accounts=accounts,
            account_waiting_orders=SqlAlchemyWaitingOrderRepositoryAdapter(engine, tenant_id),
            allocated_capital=flows,
            sealer=sealer,
            exchanges=exchanges,
            virtual_balances=simulated,
            account_state=account_state,
            position_closing=position_closing,
            waiting_cancellation=waiting_orders,
            manual_closings=RecordManualClosingUseCase(
                flows,
                flow_openings,
                closed_positions,
                closing_notice,
                exit_plans,
                QuotaClosings(ledger_recording, flow_ledger),
            ),
            verification=verification,
            sources=sources,
            source_credentials=source_credentials,
            source_secrets_sealer=source_secrets_sealer(tenant_id),
            source_trials=source_trials,
            provider_keys=provider_keys,
            provider_key_sealer=provider_key_sealer(tenant_id),
            provider_key_usage=flows,
            model_catalogs=model_catalogs,
            flows=flows,
            running_verifications=SqlAlchemyRunningVerificationsAdapter(engine),
            flow_checks=FlowChecks(
                accounts=FlowAccountPorts(accounts, account_activity, flow_ledger),
                markets=markets,
                models=SelectModelUseCase(flow_models, provider_keys),
                sources=SelectSourceUseCase(sources, source_credentials),
                strategy_sources=SelectStrategySourcesUseCase(
                    sources, SelectSourceUseCase(sources, source_credentials)
                ),
            ),
            flow_positions=flow_positions,
            closing_ports=closing_ports,
            account_removal=AccountRemovalPorts(account_state, accounts),
            account_activity=account_activity,
            account_transfers=worker_account_activity,
            flow_ledger=flow_ledger,
            ledger_recording=ledger_recording,
            on_demand_cycles=on_demand_cycles,
            flow_operations=SqlAlchemyFlowOperationsAdapter(engine, tenant_id),
            link_codes=SqlAlchemyLinkCodeRepositoryAdapter(engine, tenant_id),
            bot_identity=bot_identity,
            linked_chats=SqlAlchemyLinkedChatRepositoryAdapter(engine, tenant_id),
            notifier=notifier,
            flow_status=flow_status,
            notification_emails=SqlAlchemyNotificationEmailRepositoryAdapter(engine, tenant_id),
            mail_servers=SqlAlchemyMailServerRepositoryAdapter(engine, tenant_id),
            mail_password_sealer=mail_password_sealer(tenant_id),
            email_tests=email_tests,
            channel_preferences=SqlAlchemyChannelPreferencesRepositoryAdapter(engine, tenant_id),
            notified_flows=SqlAlchemyNotifiedFlowsAdapter(engine, tenant_id),
            clock=system_clock_adapters().now,
            closed_positions=closed_positions,
            exit_plans=exit_plans,
            protection_levels=SqlAlchemyFlowProtectionLevelsAdapter(engine, tenant_id),
            watched_positions=SqlAlchemyWatchedPositionsAdapter(engine, tenant_id),
            waiting_orders=SqlAlchemyFlowWaitingOrdersAdapter(engine, tenant_id),
            cycle_history=cycle_history,
            decision_history=cycle_history,
            flow_directory=flows,
            flow_summaries=ListFlowSummariesUseCase(flows, accounts, SqlAlchemyFlowTimingAdapter(engine, tenant_id)),
            flow_timing=SqlAlchemyFlowTimingAdapter(engine, tenant_id),
            past_decisions=SqlAlchemyPastDecisionsAdapter(engine, tenant_id),
            equity_snapshots=SqlAlchemyEquitySnapshotRepositoryAdapter(engine, tenant_id),
            equity_readings=SqlAlchemyEquityReadingRepositoryAdapter(engine, tenant_id),
            openings_suspensions=SqlAlchemyOpeningsSuspensionAdapter(engine, tenant_id),
            flow_forecasts=SqlAlchemyForecastRepositoryAdapter(engine, tenant_id),
            historical_cycles=history,
            historical_closed_positions=history,
            historical_orders=history,
            reconciliation=SqlAlchemyReconciliationRepositoryAdapter(engine, tenant_id),
            account_thresholds=accounts,
            account_names=accounts,
            automatic_pause=SqlAlchemyAutomaticPauseAdapter(engine, tenant_id),
            emergency_closings=SqlAlchemyEmergencyClosingLogAdapter(engine, tenant_id),
            alerts=alerts,
            alert_resolution=alerts,
            notification_inbox=SqlAlchemyNotificationInboxAdapter(engine, tenant_id),
            agent_message_limit=agent_message_limit,
            environment=environment,
            settlement_currency=HYPERLIQUID_SETTLEMENT_CURRENCY,
            flow_universes=SqlAlchemyFlowUniverseRepositoryAdapter(engine, tenant_id),
            universe_markets=markets,
            trials=SqlAlchemyTrialRepositoryAdapter(engine, tenant_id),
            model_descriptions=FindModelUseCase(flow_models),
            model_cutoffs=SqlAlchemyModelCutoffRepositoryAdapter(engine, tenant_id),
        )
        return TenantUseCases.on(tenant_id, ports)

    return for_tenant


def worker_use_cases(
    engine: SqlAlchemyEngine,
    openers: tuple[SodiumCredentialOpenerAdapter, Callable[[TenantId], SodiumMailPasswordOpenerAdapter]],
    trading: tuple[str, Slippage, HyperliquidAdaptersOfInstallation, SimulatedExecution],
    notifications: tuple[OutboxPort, MailerPort, NotificationLinkPort],
    cycles: tuple[Callable[[TenantId], WorkerCycle], SourceSystems, SodiumSourceSecretsOpenerAdapter],
) -> Callable[[TenantId], WorkerUseCases]:
    """Builds, for each request of the API, the worker use cases on adapters bound to the tenant it names.

    The cycle asked for now runs on the graph of the planned cycles, composed only when the request asks for it; the
    trial of a source reads it as a cycle of the interval of a flow that names none (R6.3.1).
    """
    cycle_for, systems, source_secrets_opener = cycles
    environment, slippage, hyperliquid, simulation = trading
    verification_exchanges, *_ = hyperliquid
    opener, mail_password_opener = openers
    outbox, mailer, links = notifications

    verification_failures = FailureNames(VerificationAccountNotFoundError, VerificationStepError)

    def for_tenant(tenant_id: TenantId) -> WorkerUseCases:
        exchanges, markets, order_exchanges, activity_readers, executions_readers, _ = exchanges_of_tenant(
            engine, simulation, hyperliquid, tenant_id
        )
        accounts = SqlAlchemyAccountRepositoryAdapter(engine, tenant_id)
        orders = SqlAlchemyOrderRepositoryAdapter(engine, tenant_id)
        access = OpenTradingAccessUseCase(accounts, opener)
        read_exchange_state = ReadExchangeStateUseCase(accounts, opener, exchanges)
        protections = SqlAlchemyProtectionRepositoryAdapter(engine, tenant_id)
        cancel_protections = CancelProtectionsUseCase(access, order_exchanges, protections)
        shared = shared_assets_of(engine, opener, (hyperliquid, simulation), tenant_id)
        align = AlignQuotaProtectionsUseCase(order_exchanges, protections, shared)
        clock = system_clock_adapters()
        close_exchange_position = CloseExchangePositionUseCase(
            access,
            order_exchanges,
            orders,
            slippage,
            cancel_protections,
            shared,
            align,
            TransientRetry(system_clock_pause_adapters(), clock),
        )
        open_position = OpenPositionUseCase(access, order_exchanges, orders, slippage)
        read_market = ReadMarketUseCase(access, order_exchanges)
        return WorkerUseCases(
            follow_waiting_orders=waiting_orders_of(
                engine, opener, (slippage, hyperliquid, simulation), (outbox, links), tenant_id
            ),
            read_exchange_state=read_exchange_state,
            close_exchange_position=close_exchange_position,
            run_exchange_verification=RunExchangeVerificationUseCase(
                VerificationReadings(
                    ReadAccountForVerificationUseCase(accounts, opener, verification_exchanges),
                    SqlAlchemyFlowRepositoryAdapter(engine, tenant_id),
                ),
                ProcedureOrders(
                    ReadMinimumValueUseCase(read_market, verification_failures),
                    OpenVerificationPositionUseCase(open_position, verification_failures),
                    CloseVerificationPositionUseCase(close_exchange_position, verification_failures),
                ),
                SqlAlchemyVerificationRunRepositoryAdapter(engine, tenant_id),
                environment,
                system_clock_adapters().now,
            ),
            notify=notify_for(engine, outbox, links, tenant_id),
            send_test_email=SendTestEmailUseCase(
                SqlAlchemyNotificationEmailRepositoryAdapter(engine, tenant_id),
                mail_server_access_for(engine, mail_password_opener, tenant_id),
                mailer,
            ),
            read_account_activity=account_activity_of(engine, opener, tenant_id, (activity_readers, markets)),
            read_account_transfers=ReadAccountTransfersUseCase(accounts, opener, activity_readers),
            record_account_executions=RecordAccountExecutionsUseCase(
                SqlAlchemyFlowRepositoryAdapter(engine, tenant_id),
                ReadAccountExecutionsUseCase(accounts, opener, executions_readers),
                SqlAlchemyPlatformOrdersAdapter(engine, tenant_id),
                SqlAlchemyFlowLedgerAdapter(engine, tenant_id),
                account_activity_of(engine, opener, tenant_id, (activity_readers, markets)),
            ),
            run_cycle_on_demand=RunCycleOnDemandUseCase(
                SqlAlchemyFlowRepositoryAdapter(engine, tenant_id),
                SqlAlchemyFlowTimingAdapter(engine, tenant_id),
                system_clock_adapters(),
                lambda command: cycle_for(tenant_id).execute(command),
            ),
            try_source_adapter=TrySourceAdapterUseCase(
                systems,
                SqlAlchemyForecastRepositoryAdapter(engine, tenant_id),
                OpenSourceCredentialsUseCase(
                    SqlAlchemySourceCredentialsRepositoryAdapter(engine, tenant_id), source_secrets_opener
                ),
                TrialServices(
                    ThreadPoolConcurrentCallsAdapter(),
                    ThreadPoolParallelReadsAdapter(),
                    system_clock_adapters(),
                    DEFAULT_CYCLE_INTERVAL,
                ),
            ),
        )

    return for_tenant


def cycle_of(
    engine: SqlAlchemyEngine,
    openers: tuple[SodiumCredentialOpenerAdapter, SodiumProviderKeyOpenerAdapter, SodiumSourceSecretsOpenerAdapter],
    trading: tuple[str, Slippage, HyperliquidAdaptersOfInstallation, SimulatedExecution],
    notifications: tuple[OutboxPort, NotificationLinkPort],
    models_and_sources: tuple[ModelGateways, SourceSystems],
) -> Callable[[TenantId], WorkerCycle]:
    """Builds, for each cycle, its graph on the adapters bound to the tenant of its flow (ADR 0042, ADR 0104).

    The clock, the models, the sources and the exchanges are the same for every tenant.
    """
    environment, slippage, hyperliquid, simulation = trading
    models, systems = models_and_sources
    opener, provider_key_opener, source_secrets_opener = openers
    clock = system_clock_adapters()
    lock = SqlAlchemyFlowLockAdapter(engine)

    def cycle_for(tenant_id: TenantId) -> WorkerCycle:
        exchanges, markets, order_exchanges, activity_readers, executions_readers, _ = exchanges_of_tenant(
            engine, simulation, hyperliquid, tenant_id
        )
        accounts = SqlAlchemyAccountRepositoryAdapter(engine, tenant_id)
        orders = SqlAlchemyOrderRepositoryAdapter(engine, tenant_id)
        access = OpenTradingAccessUseCase(accounts, opener)
        flows = SqlAlchemyFlowRepositoryAdapter(engine, tenant_id)
        openings = SqlAlchemyFlowOpeningsAdapter(engine, tenant_id)
        exit_plans = SqlAlchemyExitPlanRepositoryAdapter(engine, tenant_id)
        notify = notify_for(engine, *notifications, tenant_id)
        notify_flow = NotifyFlowEventUseCase(
            notify, SqlAlchemyFlowStatusAdapter(engine, tenant_id, HYPERLIQUID_SETTLEMENT_CURRENCY)
        )
        closed_positions = SqlAlchemyClosedPositionRepositoryAdapter(engine, tenant_id)
        notices = process_memory_cycle_notices_adapters()
        closing_notice = ProcessMemoryPositionClosedNoticeAdapter(
            NotifyPositionClosedUseCase(notify_flow, HYPERLIQUID_SETTLEMENT_CURRENCY), notices
        )
        activity = account_activity_of(engine, opener, tenant_id, (activity_readers, markets))
        ledger = SqlAlchemyFlowLedgerAdapter(engine, tenant_id)
        protections = SqlAlchemyProtectionRepositoryAdapter(engine, tenant_id)
        protection_levels = SqlAlchemyFlowProtectionLevelsAdapter(engine, tenant_id)
        watched = SqlAlchemyWatchedPositionsAdapter(engine, tenant_id)
        records = OpenPositionRecords(
            exit_plans, protection_levels, watched, SqlAlchemyFlowWaitingOrdersAdapter(engine, tenant_id)
        )
        cancel_protections = CancelProtectionsUseCase(access, order_exchanges, protections)
        record_executions = RecordAccountExecutionsUseCase(
            flows,
            ReadAccountExecutionsUseCase(accounts, opener, executions_readers),
            SqlAlchemyPlatformOrdersAdapter(engine, tenant_id),
            ledger,
            activity,
        )
        readings = SqlAlchemyReconciliationRepositoryAdapter(engine, tenant_id)
        alerts = SqlAlchemyAlertRepositoryAdapter(engine, tenant_id)
        reconcile_for_cycle = ReconcileAccountForCycleUseCase(
            account_reconciliation(
                engine, tenant_id, (notify, closing_notice), (activity, record_executions, cancel_protections)
            ),
            AccountReconciliationExclusion(flows, SqlAlchemyAccountReconciliationLockAdapter(engine)),
        )
        read_cycle_flow = ReadCycleFlowUseCase(
            flows,
            SqlAlchemyFlowTimingAdapter(engine, tenant_id),
            CycleAccountReadings(
                ReadCycleAccountUseCase(accounts, accounts, opener, exchanges),
                RecordWaitingProtectionsUseCase(access, order_exchanges, protections),
                accounts,
            ),
            ReadCycleFlowStateUseCase(
                ReadFlowStateUseCase(
                    flows,
                    AccountReadings(activity, HYPERLIQUID_SETTLEMENT_CURRENCY),
                    ledger,
                    records,
                    ClosingReadings(closed_positions, clock.now),
                ),
                reconcile_for_cycle,
            ),
            readings,
        )
        follow_flow_orders = FollowFlowOrdersUseCase(
            FlowOrderFollowers(
                ProcessMemoryOrderRejectedNoticeAdapter(NotifyOrderRejectedUseCase(notify_flow), notices),
                ProcessMemoryPositionOpenedNoticeAdapter(
                    NotifyPositionOpenedUseCase(notify_flow, HYPERLIQUID_SETTLEMENT_CURRENCY), notices
                ),
                RecordFlowClosingUseCase(flows, openings, closed_positions, closing_notice, exit_plans),
            )
        )
        check_risk = CheckRiskUseCase(markets)
        waiting_orders = waiting_orders_of(
            engine, opener, (slippage, hyperliquid, simulation), notifications, tenant_id
        )
        loss_guard = GuardFlowLossUseCase(
            SqlAlchemyOpeningsSuspensionAdapter(engine, tenant_id),
            SqlAlchemyEquitySnapshotRepositoryAdapter(engine, tenant_id),
            ProcessMemoryOpeningsSuspendedNoticeAdapter(NotifyOpeningsSuspendedUseCase(notify_flow), notices),
            clock,
            CancelFlowWaitingOrdersUseCase(waiting_orders),
        )
        reduced_notice = ProcessMemoryOpeningReducedNoticeAdapter(
            NotifyOpeningReducedUseCase(notify_flow, HYPERLIQUID_SETTLEMENT_CURRENCY), notices
        )
        blocked_notice = ProcessMemoryOpeningBlockedNoticeAdapter(NotifyOpeningBlockedUseCase(notify_flow), notices)
        retry = TransientRetry(system_clock_pause_adapters(), clock)
        shared = shared_assets_of(engine, opener, (hyperliquid, simulation), tenant_id)
        align = AlignQuotaProtectionsUseCase(order_exchanges, protections, shared)
        execute_flow_orders = ExecuteFlowOrdersUseCase(
            access,
            order_exchanges,
            orders,
            slippage,
            FlowOrderProtection(
                ProtectFlowPositionUseCase(order_exchanges, protections, orders, slippage, shared, align),
                cancel_protections,
                UpdateFlowProtectionUseCase(order_exchanges, protections, shared, align),
                align,
            ),
            retry,
            PlaceWaitingOrderUseCase(
                order_exchanges,
                SqlAlchemyWaitingOrderRepositoryAdapter(engine, tenant_id),
                orders,
                slippage,
                clock,
            ),
            shared,
        )
        send_orders = SendCycleOrdersUseCase(
            ExecuteCycleOrdersUseCase(
                execute_flow_orders,
                follow_flow_orders,
                ProtectOpenPositionsUseCase(access, order_exchanges, protections, retry, shared, align),
            ),
            openings,
            flows,
            records,
        )
        steps = CycleSteps(
            start=StartCycleFlowUseCase(
                ConcludeFlowWaitingOrdersUseCase(waiting_orders),
                reconcile_for_cycle,
                read_cycle_flow,
                ReadRoundTripCostUseCase(accounts, opener, activity_readers),
                RefreshFlowUniverseUseCase(
                    flows,
                    UniversePorts(
                        SqlAlchemyFlowUniverseRepositoryAdapter(engine, tenant_id),
                        UniverseMarkets(accounts, markets),
                        CloseUniverseExitsUseCase(execute_flow_orders, follow_flow_orders),
                    ),
                ),
            ),
            sources=ReadCycleSourceUseCase(
                CollectCycleSourceUseCase(
                    systems,
                    SqlAlchemyForecastRepositoryAdapter(engine, tenant_id),
                    SqlAlchemySampleRepositoryAdapter(engine, tenant_id),
                    SourceCredentialServices(
                        SqlAlchemySourceCredentialsRepositoryAdapter(engine, tenant_id),
                        source_secrets_opener,
                        NotifySourceCredentialsRejectedUseCase(notify),
                    ),
                    ThreadPoolParallelReadsAdapter(),
                ),
                clock,
            ),
            calls=ThreadPoolConcurrentCallsAdapter(),
            context=ComposeCycleContextUseCase(
                ComposeAgentContextUseCase(),
                ListAgentActionsUseCase(),
                AggregateCycleSourcesUseCase(),
                clock,
                MemoryReadings(SqlAlchemyPastDecisionsAdapter(engine, tenant_id), closed_positions),
            ),
            agent=DecideCycleUseCase(
                AskFlowAgentUseCase(
                    ComposeAgentContextUseCase(),
                    AskAgentUseCase(
                        models,
                        SqlAlchemyProviderKeyRepositoryAdapter(engine, tenant_id),
                        provider_key_opener,
                        system_clock_pause_adapters(),
                    ),
                )
            ),
            risk=ReviewCycleRiskUseCase(check_risk, loss_guard, reduced_notice, blocked_notice),
            orders=send_orders,
            openings_after_closes=OpenAfterClosesUseCase(
                record_executions,
                read_cycle_flow,
                check_risk,
                loss_guard,
                reduced_notice,
                blocked_notice,
                send_orders,
                retry,
            ),
            end=EndCycleFlowUseCase(reconcile_for_cycle, read_cycle_flow),
            journal=JsonCycleJournalAdapter(environment),
        )
        cycles = SqlAlchemyCycleRepositoryAdapter(engine, tenant_id)
        pause = PauseAffectedFlowsUseCase(
            flows, SqlAlchemyAutomaticPauseAdapter(engine, tenant_id), NotifyFlowPausedUseCase(notify_flow, alerts)
        )
        guards = CycleGuards(
            cycles=cycles,
            lock=lock,
            pause=pause,
            clock=clock,
            failures=NotifyCycleFailureUseCase(flows, NotifyCycleFailedUseCase(notify_flow)),
            activity=ReadFlowActivityUseCase(flows),
            consecutive_failures=PauseAfterConsecutiveFailuresUseCase(flows, cycles, pause),
            expired_keys=PauseFlowsOnExpiredKeysUseCase(
                SqlAlchemyKeyExpiriesAdapter(engine, tenant_id), flows, pause, clock
            ),
        )
        checkpoints = SqlAlchemyCycleCheckpointsAdapter(engine, tenant_id)
        equity = RecordCycleEquityUseCase(SqlAlchemyEquitySnapshotRepositoryAdapter(engine, tenant_id))
        return RunCycleUseCase(CycleGraph(steps, cycles, checkpoints, retry), guards, equity, notices)

    return cycle_for


def check_key_expiries(
    engine: SqlAlchemyEngine, notifications: tuple[OutboxPort, NotificationLinkPort], tenant_id: TenantId
) -> None:
    """The daily check of one tenant: the notices and alerts of its keys, then the pause of the flows of an expired key
    (R6.2.2, ADR controllo-giornaliero-delle-scadenze)."""
    clock = system_clock_adapters()
    keys = SqlAlchemyKeyExpiriesAdapter(engine, tenant_id)
    alerts = SqlAlchemyAlertRepositoryAdapter(engine, tenant_id)
    notify = notify_for(engine, *notifications, tenant_id)
    notices = SqlAlchemyKeyExpiryNoticeRepositoryAdapter(engine, tenant_id)
    CheckKeyExpiriesUseCase(keys, notices, alerts, notify, clock).execute()
    flows = SqlAlchemyFlowRepositoryAdapter(engine, tenant_id)
    notify_flow = NotifyFlowEventUseCase(
        notify, SqlAlchemyFlowStatusAdapter(engine, tenant_id, HYPERLIQUID_SETTLEMENT_CURRENCY)
    )
    pause = PauseAffectedFlowsUseCase(
        flows, SqlAlchemyAutomaticPauseAdapter(engine, tenant_id), NotifyFlowPausedUseCase(notify_flow, alerts)
    )
    PauseFlowsOnExpiredKeysUseCase(keys, flows, pause, clock).execute(PauseFlowsOnExpiredKeysCommand())


def account_activity_of(
    engine: SqlAlchemyEngine,
    opener: SodiumCredentialOpenerAdapter,
    tenant_id: TenantId,
    exchanges: tuple[Mapping[str, ActivityReaderPort], Mapping[str, AssetPricePort]],
) -> ReadAccountActivityUseCase:
    """The reading of the accounts of the tenant on their exchanges, with the market price of the assets whose quotas
    cancel each other out (R1.1.10)."""
    readers, markets = exchanges
    return ReadAccountActivityUseCase(
        SqlAlchemyAccountRepositoryAdapter(engine, tenant_id),
        opener,
        readers,
        QuotaPrices(SqlAlchemyFlowLedgerAdapter(engine, tenant_id), markets),
    )


def shared_assets_of(
    engine: SqlAlchemyEngine,
    opener: SodiumCredentialOpenerAdapter,
    markets: tuple[HyperliquidAdaptersOfInstallation, SimulatedExecution],
    tenant_id: TenantId,
) -> SharedAssets:
    """The assets the flows of one tenant share, as the orders of its flows meet them (R1.1.10, ADR
    aperture-e-chiusure-di-un-flusso-sulla-sua-quota)."""
    hyperliquid, simulation = markets
    _, market_readers, _, activity_readers, executions_readers, _ = exchanges_of_tenant(
        engine, simulation, hyperliquid, tenant_id
    )
    accounts = SqlAlchemyAccountRepositoryAdapter(engine, tenant_id)
    flows = SqlAlchemyFlowRepositoryAdapter(engine, tenant_id)
    ledger = SqlAlchemyFlowLedgerAdapter(engine, tenant_id)
    recording = RecordAccountExecutionsUseCase(
        flows,
        ReadAccountExecutionsUseCase(accounts, opener, executions_readers),
        SqlAlchemyPlatformOrdersAdapter(engine, tenant_id),
        ledger,
        account_activity_of(engine, opener, tenant_id, (activity_readers, market_readers)),
    )
    return SharedAssets(
        ReadAssetShareUseCase(flows, recording, ledger),
        SqlAlchemyAssetOrdersLockAdapter(engine),
        ReadAssetQuotasUseCase(flows, recording, ledger),
        CloseOffsetQuotasUseCase(flows, recording, ledger, system_clock_adapters().now),
    )


def waiting_orders_of(
    engine: SqlAlchemyEngine,
    opener: SodiumCredentialOpenerAdapter,
    trading: tuple[Slippage, HyperliquidAdaptersOfInstallation, SimulatedExecution],
    notifications: tuple[OutboxPort, NotificationLinkPort],
    tenant_id: TenantId,
) -> FollowWaitingOrdersUseCase:
    """Who follows the orders at limit of one tenant still waiting on the exchange, for the periodic check, for the
    cycles and for the events of the API; what it concludes is told at once, as no cycle holds its notices (R1.5.6,
    ADR ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti)."""
    slippage, hyperliquid, simulation = trading
    _, _, order_exchanges, *_ = exchanges_of_tenant(engine, simulation, hyperliquid, tenant_id)
    accounts = SqlAlchemyAccountRepositoryAdapter(engine, tenant_id)
    orders = SqlAlchemyOrderRepositoryAdapter(engine, tenant_id)
    access = OpenTradingAccessUseCase(accounts, opener)
    protections = SqlAlchemyProtectionRepositoryAdapter(engine, tenant_id)
    waiting = SqlAlchemyWaitingOrderRepositoryAdapter(engine, tenant_id)
    clock = system_clock_adapters()
    retry = TransientRetry(system_clock_pause_adapters(), clock)
    shared = shared_assets_of(engine, opener, (hyperliquid, simulation), tenant_id)
    notify_flow = NotifyFlowEventUseCase(
        notify_for(engine, *notifications, tenant_id),
        SqlAlchemyFlowStatusAdapter(engine, tenant_id, HYPERLIQUID_SETTLEMENT_CURRENCY),
    )
    align = AlignQuotaProtectionsUseCase(order_exchanges, protections, shared)
    protection = FlowOrderProtection(
        ProtectFlowPositionUseCase(order_exchanges, protections, orders, slippage, shared, align),
        CancelProtectionsUseCase(access, order_exchanges, protections),
        UpdateFlowProtectionUseCase(order_exchanges, protections, shared, align),
        align,
    )
    return FollowWaitingOrdersUseCase(
        access,
        order_exchanges,
        slippage,
        WaitingOrderRecords(waiting, orders, protections, waiting),
        WaitingOrderActions(
            protection,
            ExecuteFlowOrdersUseCase(
                access,
                order_exchanges,
                orders,
                slippage,
                protection,
                retry,
                PlaceWaitingOrderUseCase(order_exchanges, waiting, orders, slippage, clock),
                shared,
            ),
            FollowFlowOrdersUseCase(
                FlowOrderFollowers(
                    NotifyOrderRejectedUseCase(notify_flow),
                    NotifyPositionOpenedUseCase(notify_flow, HYPERLIQUID_SETTLEMENT_CURRENCY),
                    RecordFlowClosingUseCase(
                        SqlAlchemyFlowRepositoryAdapter(engine, tenant_id),
                        SqlAlchemyFlowOpeningsAdapter(engine, tenant_id),
                        SqlAlchemyClosedPositionRepositoryAdapter(engine, tenant_id),
                        NotifyPositionClosedUseCase(notify_flow, HYPERLIQUID_SETTLEMENT_CURRENCY),
                        SqlAlchemyExitPlanRepositoryAdapter(engine, tenant_id),
                    ),
                )
            ),
        ),
        WaitingOrderGuards(SqlAlchemyAccountReconciliationLockAdapter(engine), retry, clock, shared),
    )


def account_reconciliation(
    engine: SqlAlchemyEngine,
    tenant_id: TenantId,
    notices: tuple[NotifyUseCase, PositionClosedNoticePort],
    readings: tuple[ReadAccountActivityUseCase, RecordAccountExecutionsUseCase, CancelProtectionsUseCase],
) -> AccountReconciliation:
    """The reconciliation of an account of the tenant with the notices of its new cases, for the cycles and for the
    periodic check of the accounts with open positions (ADR 0045, Bug 778)."""
    notify, closing_notice = notices
    activity, record_executions, cancel_protections = readings
    accounts = SqlAlchemyAccountRepositoryAdapter(engine, tenant_id)
    flows = SqlAlchemyFlowRepositoryAdapter(engine, tenant_id)
    openings = SqlAlchemyFlowOpeningsAdapter(engine, tenant_id)
    closed_positions = SqlAlchemyClosedPositionRepositoryAdapter(engine, tenant_id)
    exit_plans = SqlAlchemyExitPlanRepositoryAdapter(engine, tenant_id)
    alerts = SqlAlchemyAlertRepositoryAdapter(engine, tenant_id)
    reconcile_account = ReconcileAccountUseCase(
        flows,
        activity,
        SqlAlchemyReconciliationRepositoryAdapter(engine, tenant_id),
        RecordOutsideClosingUseCase(flows, openings, closed_positions, closing_notice, exit_plans, cancel_protections),
        record_executions,
        SqlAlchemyFlowLedgerAdapter(engine, tenant_id),
        RecordProtectionClosingUseCase(
            flows, openings, closed_positions, closing_notice, exit_plans, cancel_protections
        ),
        ReconciliationAlarmPorts(
            accounts, accounts, NotifyReconciliationAlarmUseCase(notify, alerts, HYPERLIQUID_SETTLEMENT_CURRENCY)
        ),
        alerts,
    )
    return AccountReconciliation(
        reconcile_account,
        NotifyUnattributableUseCase(
            accounts,
            UnattributableNotices(
                NotifyUnattributablePositionUseCase(notify, alerts),
                NotifyUnattributableFillUseCase(notify, alerts),
            ),
        ),
    )


def reconcile_open_accounts(
    engine: SqlAlchemyEngine,
    opener: SodiumCredentialOpenerAdapter,
    trading: tuple[Slippage, HyperliquidAdaptersOfInstallation, SimulatedExecution],
    notifications: tuple[OutboxPort, NotificationLinkPort],
    tenant_id: TenantId,
) -> None:
    """The check of one tenant: its accounts whose flows hold open positions, reconciled once their interval has passed,
    holding the account apart from the flows; a closing is told at once, as no cycle holds its notices (Bug 778, ADR
    riconciliazione-periodica-dei-conti-con-posizioni-aperte). The orders at limit waiting on each account are followed
    first (R1.5.6, ADR ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti)."""
    _, hyperliquid, simulation = trading
    _, markets, order_exchanges, activity_readers, executions_readers, _ = exchanges_of_tenant(
        engine, simulation, hyperliquid, tenant_id
    )
    accounts = SqlAlchemyAccountRepositoryAdapter(engine, tenant_id)
    flows = SqlAlchemyFlowRepositoryAdapter(engine, tenant_id)
    notify = notify_for(engine, *notifications, tenant_id)
    notify_flow = NotifyFlowEventUseCase(
        notify, SqlAlchemyFlowStatusAdapter(engine, tenant_id, HYPERLIQUID_SETTLEMENT_CURRENCY)
    )
    record_executions = RecordAccountExecutionsUseCase(
        flows,
        ReadAccountExecutionsUseCase(accounts, opener, executions_readers),
        SqlAlchemyPlatformOrdersAdapter(engine, tenant_id),
        SqlAlchemyFlowLedgerAdapter(engine, tenant_id),
        account_activity_of(engine, opener, tenant_id, (activity_readers, markets)),
    )
    cancel_protections = CancelProtectionsUseCase(
        OpenTradingAccessUseCase(accounts, opener),
        order_exchanges,
        SqlAlchemyProtectionRepositoryAdapter(engine, tenant_id),
    )
    ReconcileOpenAccountsUseCase(
        flows,
        OpenAccountReadings(
            SqlAlchemyReconciliationRepositoryAdapter(engine, tenant_id), accounts, system_clock_adapters()
        ),
        SqlAlchemyAccountReconciliationLockAdapter(engine),
        account_reconciliation(
            engine,
            tenant_id,
            (notify, NotifyPositionClosedUseCase(notify_flow, HYPERLIQUID_SETTLEMENT_CURRENCY)),
            (
                account_activity_of(engine, opener, tenant_id, (activity_readers, markets)),
                record_executions,
                cancel_protections,
            ),
        ),
        FollowAccountWaitingOrdersUseCase(waiting_orders_of(engine, opener, trading, notifications, tenant_id)),
        RecordFlowValuesUseCase(
            flows,
            SqlAlchemyFlowLedgerAdapter(engine, tenant_id),
            SqlAlchemyEquityReadingRepositoryAdapter(engine, tenant_id),
        ),
    ).execute(ReconcileOpenAccountsCommand())


def follow_trailing_stops(
    engine: SqlAlchemyEngine,
    opener: SodiumCredentialOpenerAdapter,
    markets: tuple[HyperliquidAdaptersOfInstallation, SimulatedExecution],
    tenant_id: TenantId,
) -> None:
    """The check of one tenant: the stops that follow the price of its flows, moved through the replacement of the
    update of the exit plan, with the lock the cycles hold (R5.5.1, ADR sorveglianza-del-prezzo-per-lo-stop-che-segue).
    """
    hyperliquid, simulation = markets
    _, market_readers, order_exchanges, activity_readers, *_ = exchanges_of_tenant(
        engine, simulation, hyperliquid, tenant_id
    )
    accounts = SqlAlchemyAccountRepositoryAdapter(engine, tenant_id)
    clock = system_clock_adapters()
    retry = TransientRetry(system_clock_pause_adapters(), clock)
    access = OpenTradingAccessUseCase(accounts, opener)
    protections = SqlAlchemyProtectionRepositoryAdapter(engine, tenant_id)
    shared = shared_assets_of(engine, opener, markets, tenant_id)
    align = AlignQuotaProtectionsUseCase(order_exchanges, protections, shared)
    move = MoveFlowStopUseCase(access, UpdateFlowProtectionUseCase(order_exchanges, protections, shared, align), retry)
    FollowTrailingStopsUseCase(
        SqlAlchemyFlowRepositoryAdapter(engine, tenant_id),
        SqlAlchemyWatchedPositionsAdapter(engine, tenant_id),
        SqlAlchemyFlowLockAdapter(engine),
        WatchedPositionReadings(
            account_activity_of(engine, opener, tenant_id, (activity_readers, market_readers)),
            SqlAlchemyFlowOpeningsAdapter(engine, tenant_id),
            SqlAlchemyFlowProtectionLevelsAdapter(engine, tenant_id),
            SqlAlchemyFlowLedgerAdapter(engine, tenant_id),
        ),
        StopMoves(move, retry, clock),
    ).execute(FollowTrailingStopsCommand())


def watch_stops(
    engine: SqlAlchemyEngine,
    opener: SodiumCredentialOpenerAdapter,
    trading: tuple[Slippage, HyperliquidAdaptersOfInstallation, SimulatedExecution],
    notifications: tuple[OutboxPort, NotificationLinkPort],
    tenant_id: TenantId,
) -> None:
    """The check of every minute of one tenant: the stops that follow the price, then the stops of the quotas of the
    shared assets (R5.5.1, R1.1.10)."""
    _, hyperliquid, simulation = trading
    follow_trailing_stops(engine, opener, (hyperliquid, simulation), tenant_id)
    guard_quota_stops(engine, opener, trading, notifications, tenant_id)


def guard_quota_stops(
    engine: SqlAlchemyEngine,
    opener: SodiumCredentialOpenerAdapter,
    trading: tuple[Slippage, HyperliquidAdaptersOfInstallation, SimulatedExecution],
    notifications: tuple[OutboxPort, NotificationLinkPort],
    tenant_id: TenantId,
) -> None:
    """The check of one tenant: the stops of the quotas of its shared assets that do not wait on the exchange, closed
    when the price reaches them, and what waits there set again (R1.1.10, ADR
    stop-delle-quote-sull-exchange-e-sorvegliati)."""
    slippage, hyperliquid, simulation = trading
    _, _, order_exchanges, *_ = exchanges_of_tenant(engine, simulation, hyperliquid, tenant_id)
    accounts = SqlAlchemyAccountRepositoryAdapter(engine, tenant_id)
    flows = SqlAlchemyFlowRepositoryAdapter(engine, tenant_id)
    access = OpenTradingAccessUseCase(accounts, opener)
    protections = SqlAlchemyProtectionRepositoryAdapter(engine, tenant_id)
    shared = shared_assets_of(engine, opener, (hyperliquid, simulation), tenant_id)
    notify_flow = NotifyFlowEventUseCase(
        notify_for(engine, *notifications, tenant_id),
        SqlAlchemyFlowStatusAdapter(engine, tenant_id, HYPERLIQUID_SETTLEMENT_CURRENCY),
    )
    history = RecordProtectionClosingUseCase(
        flows,
        SqlAlchemyFlowOpeningsAdapter(engine, tenant_id),
        SqlAlchemyClosedPositionRepositoryAdapter(engine, tenant_id),
        NotifyPositionClosedUseCase(notify_flow, HYPERLIQUID_SETTLEMENT_CURRENCY),
        SqlAlchemyExitPlanRepositoryAdapter(engine, tenant_id),
        CancelProtectionsUseCase(access, order_exchanges, protections),
    )
    GuardQuotaStopsUseCase(
        ListSharedAssetsUseCase(flows, SqlAlchemyFlowLedgerAdapter(engine, tenant_id)),
        access,
        order_exchanges,
        QuotaStopRecords(
            protections,
            SqlAlchemyOrderRepositoryAdapter(engine, tenant_id),
            RecordQuotaStopClosingUseCase(history),
        ),
        slippage,
        shared,
        AlignQuotaProtectionsUseCase(order_exchanges, protections, shared),
        TransientRetry(system_clock_pause_adapters(), system_clock_adapters()),
    ).execute(GuardQuotaStopsCommand())


def notify_for(
    engine: SqlAlchemyEngine, outbox: OutboxPort, links: NotificationLinkPort, tenant_id: TenantId
) -> NotifyUseCase:
    return NotifyUseCase(
        SqlAlchemyLinkedChatRepositoryAdapter(engine, tenant_id),
        SqlAlchemyNotificationEmailRepositoryAdapter(engine, tenant_id),
        SqlAlchemyMailServerRepositoryAdapter(engine, tenant_id),
        outbox,
        NotificationRoutes(SqlAlchemyChannelPreferencesRepositoryAdapter(engine, tenant_id), links),
        NotificationInbox(SqlAlchemyNotificationInboxAdapter(engine, tenant_id), system_clock_adapters()),
    )


def mail_server_access_for(
    engine: SqlAlchemyEngine,
    opener_of: Callable[[TenantId], SodiumMailPasswordOpenerAdapter],
    tenant_id: TenantId,
) -> MailServerAccess:
    """The mail server of the tenant of an email and the opener of its password, in the worker alone (ADR
    invio-dal-server-di-posta-del-tenant)."""
    return MailServerAccess(SqlAlchemyMailServerRepositoryAdapter(engine, tenant_id), opener_of(tenant_id))


def link_stores_for(engine: SqlAlchemyEngine, tenant_id: TenantId) -> LinkStores:
    return LinkStores(
        SqlAlchemyLinkCodeRepositoryAdapter(engine, tenant_id),
        SqlAlchemyLinkedChatRepositoryAdapter(engine, tenant_id),
    )


def source_systems(hyperliquid: HyperliquidAdaptersOfInstallation, forecaster: PriceForecasterPort) -> SourceSystems:
    """The adapters of the sources, the same in the api and in the worker: their declarations need no secret (R4.1.1,
    ADR fonti-con-adapter-dichiarati)."""
    *_, prices, market, _ = hyperliquid
    return SourceSystems(
        (alternative_me_adapters(), coinmarketcap_adapters()),
        rss_adapters(),
        prices,
        forecaster,
        market,
        (arkham_adapters(),),
        (binance_adapters(),),
        (lunarcrush_adapters(),),
    )


def worker_source_systems(
    hyperliquid: HyperliquidAdaptersOfInstallation, forecaster: PriceForecasterPort
) -> SourceSystems:
    """The adapters of the sources of the worker, where the cycles and the trials read the market: the current values
    of the market are remembered in the process, one store for cycles and trials (R5.5.8, ADR
    valori-correnti-del-mercato-letti-una-volta-per-raccolta)."""
    systems = source_systems(hyperliquid, forecaster)
    return replace(systems, market=process_memory_market_data_adapters(systems.market))


type ExchangesOfTenant = tuple[
    dict[str, HyperliquidExchangeAdapter | SqlAlchemySimulatedExchangeAdapter],
    dict[str, HyperliquidMarketsAdapter],
    dict[str, ExchangeConnection],
    dict[str, HyperliquidAccountActivityAdapter | SqlAlchemySimulatedExchangeAdapter],
    dict[str, HyperliquidAccountExecutionsAdapter | SqlAlchemySimulatedExchangeAdapter],
    SimulatedExchangeOfTenant,
]


def exchanges_of_tenant(
    engine: SqlAlchemyEngine,
    simulation: SimulatedExecution,
    hyperliquid: HyperliquidAdaptersOfInstallation,
    tenant_id: TenantId,
) -> ExchangesOfTenant:
    """The exchanges an account of the tenant can be on, by name (ADR 0152): those of the installation, and the
    simulated exchange, which reads the real market and keeps the accounts of the tenant (R6.3.2, ADR
    exchange-simulato-con-porte-di-lettura-e-scrittura). One name gives every port of its exchange.
    """
    exchanges, markets, order_exchanges, activity_readers, executions_readers, real_market, *_ = hyperliquid
    real_orders, real_markets = real_market
    simulated = sqlalchemy_simulated_exchange_adapters(engine, simulation, tenant_id, HYPERLIQUID_TAKER_FEE_RATE)
    return (
        {**exchanges, **simulated},
        {**markets, **dict.fromkeys(simulated, real_markets)},
        {
            **order_exchanges,
            **{name: ExchangeConnection(real_orders, adapter, adapter) for name, adapter in simulated.items()},
        },
        {**activity_readers, **simulated},
        {**executions_readers, **simulated},
        simulated,
    )


def create_application(configuration: Mapping[str, str] = PROCESS_ENVIRONMENT) -> ApiApplication:
    source = ConfigurationSource(configuration)
    grafana_cloud_telemetry_adapters(source, "autotrading-api")
    engine = sqlalchemy_adapters(source)
    resolve_tenant = ResolveTenantUseCase(SqlAlchemyTenantRepositoryAdapter(engine))
    for_tenant = api_tenant_use_cases(
        engine,
        libsodium_sealing_adapters(source),
        (
            source.environment(),
            forecaster_adapters(source),
            sqlalchemy_simulation_adapters(source),
            api_agent_message_limit_adapters(source),
        ),
        (worker_adapters(source), process_memory_adapters()),
        worker_model_catalog_adapters(source),
    )
    return api_adapters(source, resolve_tenant, for_tenant, oidc_adapters(source))


def create_mcp_application(configuration: Mapping[str, str] = PROCESS_ENVIRONMENT) -> McpApplication:
    """The MCP server: the use cases of the API for the tenant of the request, in a container of its own (ADR
    server-mcp-in-un-container-proprio-con-accesso-entra)."""
    source = ConfigurationSource(configuration)
    engine = sqlalchemy_adapters(source)
    resolve_tenant = ResolveTenantUseCase(SqlAlchemyTenantRepositoryAdapter(engine))
    for_tenant = api_tenant_use_cases(
        engine,
        libsodium_sealing_adapters(source),
        (
            source.environment(),
            forecaster_adapters(source),
            sqlalchemy_simulation_adapters(source),
            api_agent_message_limit_adapters(source),
        ),
        (worker_adapters(source), process_memory_adapters()),
        worker_model_catalog_adapters(source),
    )
    return mcp_adapters(source, resolve_tenant, mcp_use_cases(for_tenant), oidc_adapters(source))


def api_tenant_use_cases(
    engine: SqlAlchemyEngine,
    sealers: SealersOfTenant,
    installation: tuple[str, PriceForecasterPort, SimulatedExecution, AgentMessageLimit],
    worker: tuple[Callable[[TenantId], WorkerAdaptersOfTenant], RememberedAccountActivity],
    worker_catalogs: Mapping[str, WorkerModelCatalogAdapter],
) -> Callable[[TenantId], TenantUseCases]:
    """The use cases of the API for each tenant, with the exchanges and the models of the installation."""
    environment, forecaster, simulation, agent_message_limit = installation
    # The API never loads the LiteLLM library: it asks the worker for its catalog (ADR 0148, ADR 0149).
    catalogs: dict[str, WorkerModelCatalogAdapter | LiteLlmModelCatalogAdapter | OpenRouterModelCatalogAdapter] = {
        **worker_catalogs,
        **model_catalogs_of(openrouter_adapters()),
    }
    hyperliquid = hyperliquid_adapters()
    return tenant_use_cases(
        engine,
        sealers,
        (environment, hyperliquid, source_systems(hyperliquid, forecaster), simulation, agent_message_limit),
        worker,
        (catalogs, catalogs),
    )


def model_catalogs_of(
    gateways: Mapping[str, LiteLlmModelGatewayAdapter | OpenRouterModelGatewayAdapter],
) -> dict[str, LiteLlmModelCatalogAdapter | OpenRouterModelCatalogAdapter]:
    """The catalog of each model gateway, by the name of the gateway."""
    return {name: gateway.model_catalog() for name, gateway in gateways.items()}


def mcp_use_cases(for_tenant: Callable[[TenantId], TenantUseCases]) -> Callable[[TenantId], McpUseCases]:
    """The use cases of the API the tools of the MCP server call, the same instances for the same tenant."""

    def mcp_for_tenant(tenant_id: TenantId) -> McpUseCases:
        use_cases = for_tenant(tenant_id)
        return McpUseCases(
            list_flow_overviews=use_cases.list_flow_overviews,
            get_flow=use_cases.get_flow,
            read_flow_results=use_cases.read_flow_results,
            list_closed_positions=use_cases.list_closed_positions,
            list_cycles=use_cases.list_cycles,
            read_cycle=use_cases.read_cycle,
            read_flow_memory=use_cases.read_flow_memory,
            read_flow_statistics=use_cases.read_flow_statistics,
            rank_flows=use_cases.rank_flows,
            list_accounts=use_cases.list_accounts,
            create_flow=use_cases.create_flow,
            import_flow_strategy=use_cases.import_flow_strategy,
            duplicate_flow=use_cases.duplicate_flow,
            modify_flow=use_cases.modify_flow,
            change_flow_status=use_cases.change_flow_status,
            stop_flow=use_cases.stop_flow,
            archive_flow=use_cases.archive_flow,
            cash_out_profits=use_cases.cash_out_profits,
            change_allocated_capital=use_cases.change_allocated_capital,
            request_on_demand_cycle=use_cases.request_on_demand_cycle,
            resume_flow_openings=use_cases.resume_flow_openings,
            send_agent_message=use_cases.send_agent_message,
            register_account=use_cases.register_account,
            set_margin_mode=use_cases.set_margin_mode,
            read_account_state=use_cases.read_account_state,
            list_flow_operations=use_cases.list_flow_operations,
            list_source_offers=use_cases.list_source_offers,
            close_position=use_cases.close_position,
            preview_asset_universe=use_cases.preview_asset_universe,
            read_flow_universe=use_cases.read_flow_universe,
            read_flow_equity=use_cases.read_flow_equity,
            read_account_total=use_cases.read_account_total,
            estimate_trial=use_cases.estimate_trial,
            request_trial=use_cases.request_trial,
            list_trials=use_cases.list_trials,
            read_trial=use_cases.read_trial,
            list_trial_cycles=use_cases.list_trial_cycles,
            cancel_trial=use_cases.cancel_trial,
            delete_trial=use_cases.delete_trial,
            set_model_cutoff=use_cases.set_model_cutoff,
        )

    return mcp_for_tenant


def create_worker_application(configuration: Mapping[str, str] = PROCESS_ENVIRONMENT) -> ApiApplication:
    """The worker: the only service that receives the private key of the credentials (ADR 0007, ADR 0021)."""
    source = ConfigurationSource(configuration)
    grafana_cloud_telemetry_adapters(source, "autotrading-worker")
    environment = source.environment()
    opener, provider_key_opener, mail_password_opener, source_secrets_opener = libsodium_opening_adapters(source)
    slippage = hyperliquid_slippage_adapters(source)
    hyperliquid = hyperliquid_adapters()
    engine = sqlalchemy_adapters(source)
    simulation = sqlalchemy_simulation_adapters(source)
    messenger, inbox, start_link = telegram_adapters(source)
    mailer = smtp_adapters()
    outbox = SqlAlchemyOutboxAdapter(engine)
    links = dashboard_adapters(source)
    bot = bot_polling(inbox, lambda bot_inbox: telegram_bot(engine, bot_inbox, messenger, (outbox, links)))
    library_gateways = litellm_adapters()
    openrouter_gateways = openrouter_adapters()
    models: ModelGateways = {**library_gateways, **openrouter_gateways}
    trial_catalogs: dict[str, FlowModelsPort] = {
        **model_catalogs_of(library_gateways),
        **model_catalogs_of(openrouter_gateways),
    }
    systems = worker_source_systems(hyperliquid, forecaster_adapters(source))
    cycle_for = cycle_of(
        engine,
        (opener, provider_key_opener, source_secrets_opener),
        (environment, slippage, hyperliquid, simulation),
        (outbox, links),
        (models, systems),
    )
    for_tenant = worker_use_cases(
        engine,
        (opener, mail_password_opener),
        (environment, slippage, hyperliquid, simulation),
        (outbox, mailer, links),
        (cycle_for, systems, source_secrets_opener),
    )
    cycles = worker_cycles(engine, cycle_for, (hyperliquid, simulation))
    library_catalog = ReadModelCatalogUseCase(model_catalogs_of(library_gateways))
    deliver = DeliverOutboxMessageUseCase(
        messenger, mailer, partial(mail_server_access_for, engine, mail_password_opener)
    )
    delivery = OutboxProcessing(ProcessOutboxUseCase(outbox, deliver).execute)
    checks = ScheduledChecks(
        ScheduleKeyExpiryChecksUseCase(
            apscheduler_daily_check_adapters(),
            SqlAlchemyTenantRepositoryAdapter(engine),
            partial(check_key_expiries, engine, (outbox, links)),
        ).execute,
        ScheduleTrailingStopChecksUseCase(
            apscheduler_periodic_check_adapters(),
            SqlAlchemyTenantRepositoryAdapter(engine),
            partial(watch_stops, engine, opener, (slippage, hyperliquid, simulation), (outbox, links)),
        ).execute,
        ScheduleOpenAccountReconciliationsUseCase(
            apscheduler_periodic_check_adapters(),
            SqlAlchemyTenantRepositoryAdapter(engine),
            partial(reconcile_open_accounts, engine, opener, (slippage, hyperliquid, simulation), (outbox, links)),
        ).execute,
    )
    *_, past_market = hyperliquid
    trials = worker_trials(engine, (provider_key_opener, environment), (models, trial_catalogs, systems, past_market))
    loops = WorkerLoops(bot, cycles, delivery, checks, trials)
    return worker_api_adapters(source, for_tenant, loops, WorkerAnswers(start_link, library_catalog))


def worker_trials(
    engine: SqlAlchemyEngine,
    installation: tuple[SodiumProviderKeyOpenerAdapter, str],
    models_and_sources: tuple[ModelGateways, Mapping[str, FlowModelsPort], SourceSystems, TrialMarketHistoryPort],
) -> TrialPolling:
    """The queue of the trials of every tenant, on the past of the real market (ADR coda-delle-prove-nel-worker)."""
    provider_key_opener, environment = installation
    models, trial_catalogs, systems, past_market = models_and_sources
    history = LoadTrialHistoryUseCase(past_market)
    catalog = ListSourcesUseCase(systems)
    past = (catalog, systems, models, provider_key_opener, environment, alternative_me_adapters())
    tenants = SqlAlchemyTenantRepositoryAdapter(engine)
    clock = system_clock_adapters()

    def queue_of(tenant_id: TenantId) -> TrialQueueOfTenant:
        trials = SqlAlchemyTrialRepositoryAdapter(engine, tenant_id)
        credentials = SqlAlchemySourceCredentialsRepositoryAdapter(engine, tenant_id)
        provider_keys = SqlAlchemyProviderKeyRepositoryAdapter(engine, tenant_id)
        of_tenant = (provider_keys, SqlAlchemySampleRepositoryAdapter(engine, tenant_id))
        services = TrialRunServices(
            SqlAlchemyFlowRepositoryAdapter(engine, tenant_id),
            ConfigureTrialUseCase(
                SelectStrategySourcesUseCase(catalog, SelectSourceUseCase(catalog, credentials)),
                SelectModelUseCase(trial_catalogs, provider_keys),
            ),
            history,
            partial(trial_simulation, (*past, system_clock_pause_adapters()), of_tenant),
            clock.now,
            HYPERLIQUID_SETTLEMENT_CURRENCY,
        )
        return TrialQueueOfTenant(trials, RunTrialUseCase(trials, services).execute)

    return TrialPolling(
        RequeueInterruptedTrialsUseCase(tenants, queue_of).execute,
        RunQueuedTrialsUseCase(tenants, queue_of).execute,
    )


def trial_simulation(
    installation: tuple[
        ListSourcesUseCase, SourceSystems, ModelGateways, ProviderKeyOpenerPort, str, SentimentHistoryPort, PausePort
    ],
    of_tenant: tuple[ProviderKeyRepositoryPort, RecordedSamplesPort],
    setup: TrialSetup,
) -> TrialSimulation:
    """The graph of the decision cycle on the ports of one trial (ADR la-prova-esegue-il-grafo-del-ciclo-con-porte-
    simulate): the same strategy or agent, risk and loss guard of a cycle, on an exchange in memory that holds the
    clock; the sources as the real cycles of the flow recorded them, otherwise as their past gives them.
    """
    catalog, systems, models, provider_key_opener, environment, sentiment_history, pause = installation
    provider_keys, recorded_samples = of_tenant
    trial, configuration = setup.trial, setup.flow.flow.configuration
    exchange = process_memory_trial_exchange_adapters(
        setup.history,
        configuration,
        (trial.tenant_id, trial.subject.flow_id),
        (trial.period.since, trial.terms.capital, trial.terms.slippage_percent),
    )
    suspended, reduced, blocked, waiting, executions, cycles = process_memory_trial_silence_adapters()
    ledger = TrialLedger()
    memory = TrialMemory(exchange.closed, exchange.executed_prices)
    world = TrialWorld(setup.flow)
    read_flow = ReadTrialCycleFlowUseCase(world, exchange)
    check_risk = CheckRiskUseCase({TRIAL_EXCHANGE: exchange})
    loss_guard = GuardFlowLossUseCase(ledger, ledger, suspended, exchange, waiting)
    retry = TransientRetry(pause, exchange)
    market, reads = process_memory_trial_market_data_adapters(
        setup.history, exchange.now, systems.market.indicators_declaration()
    )
    priced = PriceSystems(market, market, reads, systems.forecaster, process_memory_trial_forecast_adapters())
    past = PastSystems(priced, process_memory_sentiment_history_adapters(sentiment_history))
    replay = ReplaySources(
        trial.subject.flow_id.value, recorded_samples, past_readers_of(past, configuration.cycle_interval.minutes)
    )
    steps = CycleSteps(
        start=StartTrialCycleUseCase(RefreshTrialUniverseUseCase(world, exchange, setup.history), read_flow),
        sources=ReadCycleSourceUseCase(CollectReplaySourceUseCase(catalog.execute(), replay), exchange),
        calls=ThreadPoolConcurrentCallsAdapter(),
        context=ComposeCycleContextUseCase(
            ComposeAgentContextUseCase(),
            ListAgentActionsUseCase(),
            AggregateCycleSourcesUseCase(),
            exchange,
            MemoryReadings(memory, memory),
        ),
        agent=DecideCycleUseCase(
            AskFlowAgentUseCase(
                ComposeAgentContextUseCase(),
                AskAgentUseCase(models, provider_keys, provider_key_opener, pause),
            )
        ),
        risk=ReviewCycleRiskUseCase(check_risk, loss_guard, reduced, blocked),
        orders=exchange,
        openings_after_closes=OpenAfterClosesUseCase(
            executions, read_flow, check_risk, loss_guard, reduced, blocked, exchange, retry
        ),
        end=EndTrialCycleUseCase(read_flow),
        journal=JsonCycleJournalAdapter(environment),
    )
    graph = CycleGraph(steps, cycles, VolatileCycleCheckpoints(), retry)
    return TrialSimulation(graph, exchange, read_flow, ledger, memory)


def telegram_bot(
    engine: SqlAlchemyEngine,
    inbox: BotInboxPort,
    messenger: MessengerPort,
    notifications: tuple[OutboxPort, NotificationLinkPort],
) -> BotPolling:
    """The only bot of the platform, in long polling inside the worker: no inbound port (ADR 0035).

    It answers a message in its chat at once; a test notification goes through the outbox like the real ones.
    """
    link_chat = LinkChatUseCase(
        SqlAlchemyLinkCodeLookupAdapter(engine),
        partial(link_stores_for, engine),
        messenger,
        system_clock_adapters().now,
    )
    test_notification = SendTestNotificationUseCase(
        SqlAlchemyLinkedChatLookupAdapter(engine), partial(notify_for, engine, *notifications), messenger
    )
    return BotPolling(AnswerBotMessagesUseCase(inbox, link_chat, test_notification).execute)


type SourcesData = tuple[SourceData, ...]


type WorkerCycle = RunCycleUseCase[
    CycleFlow, SourcesData, CycleContext | StrategyContext, CycleDecisions | StrategyDecisions, CycleOrder, object
]


def worker_cycles(
    engine: SqlAlchemyEngine,
    cycle_for: Callable[[TenantId], WorkerCycle],
    markets: tuple[HyperliquidAdaptersOfInstallation, SimulatedExecution],
) -> CyclePolling:
    """Each round plans the cycles of the flows, records the actual price beside every expired forecast (R1.3.5), and
    settles the simulated orders at limit on the real trades (R6.3.4) and the simulated positions on the real prices
    (R6.3.2)."""
    hyperliquid, simulation = markets
    *_, (real_orders, _), prices, _, _ = hyperliquid
    clock = system_clock_adapters()
    planned = ThreadsPlannedFlowsAdapter()
    plan = PlanFlowCyclesUseCase(
        SqlAlchemyScheduledFlowsAdapter(engine), planned, cycle_for, apscheduler_adapters(), clock
    )
    record_actual_prices = RecordActualPricesOfTenantsUseCase(
        prices, planned.tenants, partial(SqlAlchemyForecastRepositoryAdapter, engine)
    )
    settle_simulated_positions = SettleSimulatedPositionsUseCase(
        real_orders,
        real_orders,
        real_orders,
        SqlAlchemyTenantRepositoryAdapter(engine),
        lambda tenant_id: SqlAlchemySimulatedExchangeAdapter(engine, tenant_id, simulation, HYPERLIQUID_TAKER_FEE_RATE),
    )

    def plan_round() -> None:
        plan.execute()
        record_actual_prices.execute(RecordActualPricesCommand(clock.now()))
        settle_simulated_positions.execute(SettleSimulatedPositionsCommand(clock.now()))

    return CyclePolling(plan_round)
