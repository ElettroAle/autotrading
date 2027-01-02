"""The platform as the scenarios see it: the use cases of a tenant built on the fake adapters, as bootstrap does."""

from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from functools import cached_property
from secrets import token_hex
from typing import cast
from uuid import UUID

from autotrading.adapters.inbound.api.tenant_use_cases import TenantPorts, TenantUseCases
from autotrading.adapters.inbound.api.worker import WorkerUseCases
from autotrading.adapters.outbound.hyperliquid.exchange import MARGIN_CURRENCY as HYPERLIQUID_SETTLEMENT_CURRENCY
from autotrading.adapters.outbound.threads.concurrent_calls import ThreadPoolConcurrentCallsAdapter
from autotrading.adapters.outbound.threads.parallel_reads import ThreadPoolParallelReadsAdapter
from autotrading.application.accounts.read_exchange_state import ReadExchangeStateCommand, ReadExchangeStateUseCase
from autotrading.application.accounts.register_account import AccountRegistration, RegisterAccountCommand
from autotrading.application.flows.close_flow_positions import ClosingPorts
from autotrading.application.flows.close_offset_quotas import CloseOffsetQuotasUseCase
from autotrading.application.flows.create_flow import FlowChecks
from autotrading.application.flows.errors import FlowExchangeUnavailableError
from autotrading.application.flows.find_model import FindModelUseCase
from autotrading.application.flows.list_flow_summaries import ListFlowSummariesUseCase
from autotrading.application.flows.pause_affected_flows import PauseAffectedFlowsUseCase
from autotrading.application.flows.pause_flows_on_expired_keys import (
    PauseFlowsOnExpiredKeysCommand,
    PauseFlowsOnExpiredKeysUseCase,
)
from autotrading.application.flows.ports import AccountRemovalPorts, FlowAccountPorts
from autotrading.application.flows.read_account_activity import QuotaPrices, ReadAccountActivityUseCase
from autotrading.application.flows.read_account_executions import ReadAccountExecutionsUseCase
from autotrading.application.flows.read_account_transfers import ReadAccountTransfersUseCase
from autotrading.application.flows.read_asset_quotas import ReadAssetQuotasUseCase
from autotrading.application.flows.read_asset_share import ReadAssetShareUseCase
from autotrading.application.flows.record_account_executions import RecordAccountExecutionsUseCase
from autotrading.application.flows.record_flow_closing import RecordFlowClosingUseCase
from autotrading.application.flows.record_manual_closing import QuotaClosings, RecordManualClosingUseCase
from autotrading.application.flows.run_cycle_on_demand import CycleRun, RunCycleOnDemandCommand, RunCycleOnDemandUseCase
from autotrading.application.flows.select_model import SelectModelUseCase
from autotrading.application.flows.select_source import SelectSourceUseCase
from autotrading.application.flows.select_strategy_sources import SelectStrategySourcesUseCase
from autotrading.application.notifications.answer_bot_messages import AnswerBotMessagesUseCase
from autotrading.application.notifications.check_key_expiries import CheckKeyExpiriesUseCase
from autotrading.application.notifications.deliver_outbox_message import DeliverOutboxMessageUseCase
from autotrading.application.notifications.link_chat import LinkChatUseCase
from autotrading.application.notifications.notify import NotifyUseCase
from autotrading.application.notifications.notify_flow_event import NotifyFlowEventUseCase
from autotrading.application.notifications.notify_flow_paused import NotifyFlowPausedUseCase
from autotrading.application.notifications.notify_order_rejected import NotifyOrderRejectedUseCase
from autotrading.application.notifications.notify_position_closed import NotifyPositionClosedUseCase
from autotrading.application.notifications.notify_position_opened import NotifyPositionOpenedUseCase
from autotrading.application.notifications.ports import BotMessage, LinkStores
from autotrading.application.notifications.send_test_email import SendTestEmailUseCase
from autotrading.application.notifications.send_test_notification import SendTestNotificationUseCase
from autotrading.application.orders.cancel_protections import CancelProtectionsUseCase
from autotrading.application.orders.close_exchange_position import CloseExchangePositionUseCase
from autotrading.application.orders.close_flow_position import CloseFlowPositionUseCase
from autotrading.application.orders.follow_flow_orders import FlowOrderFollowers
from autotrading.application.orders.follow_waiting_orders import FollowWaitingOrdersUseCase
from autotrading.application.orders.open_position import OpenPositionUseCase
from autotrading.application.orders.open_trading_access import OpenTradingAccessUseCase
from autotrading.application.orders.place_waiting_order import PlaceWaitingOrderUseCase
from autotrading.application.orders.ports import ExchangeConnection
from autotrading.application.orders.read_market import ReadMarketUseCase
from autotrading.application.orders.shared_assets import SharedAssets
from autotrading.application.sources.list_sources import ListSourcesUseCase
from autotrading.application.sources.open_source_credentials import OpenSourceCredentialsUseCase
from autotrading.application.sources.try_source_adapter import TrialServices, TrySourceAdapterUseCase
from autotrading.application.tenancy.resolve_tenant import ResolveTenantCommand, ResolveTenantUseCase
from autotrading.application.verification.read_account_for_verification import ReadAccountForVerificationUseCase
from autotrading.application.verification.run_exchange_verification import (
    RunExchangeVerificationUseCase,
    VerificationReadings,
)
from autotrading.domain.accounts.account import Account
from autotrading.domain.accounts.credentials import Credentials
from autotrading.domain.agent.model_catalog import ModelCatalog
from autotrading.domain.flows.account_activity import AccountActivity
from autotrading.domain.flows.cycle_interval import DEFAULT_CYCLE_INTERVAL
from autotrading.domain.flows.emergency_closing import EmergencyClosing
from autotrading.domain.notifications.agent_message_limit import AgentMessageLimit
from autotrading.domain.notifications.chat_id import ChatId
from autotrading.domain.orders.simulation.simulated_execution import SimulatedExecution
from autotrading.domain.orders.slippage import Slippage
from autotrading.domain.tenancy.tenant_id import TenantId
from autotrading.domain.tenancy.user_id import UserId
from tests.fakes.account_activity import (
    FakeAccountActivityAdapter,
    RememberedReadings,
)
from tests.fakes.account_repository import AccountStore, InMemoryAccountRepositoryAdapter
from tests.fakes.account_state import FakeAccountStateAdapter
from tests.fakes.account_transfers import FakeAccountTransfersAdapter
from tests.fakes.activity_reader import FakeActivityReaderAdapter
from tests.fakes.alert_repository import AlertStore, InMemoryAlertRepositoryAdapter
from tests.fakes.asset_orders_exclusion import InMemoryAssetOrdersExclusionAdapter
from tests.fakes.bot_identity import FakeBotIdentityAdapter
from tests.fakes.bot_inbox import FakeBotInboxAdapter
from tests.fakes.channel_preferences_repository import (
    ChannelPreferencesStore,
    InMemoryChannelPreferencesRepositoryAdapter,
)
from tests.fakes.closed_position_repository import ClosedPositionStore, InMemoryClosedPositionRepositoryAdapter
from tests.fakes.credential_opener import FakeCredentialOpenerAdapter
from tests.fakes.credential_sealer import FakeCredentialSealerAdapter, SealedVault
from tests.fakes.cycles import (
    FakeClockAdapter,
    InMemoryAccountReconciliationLockAdapter,
    InMemoryCycleHistoryAdapter,
    InMemoryCycleRepositoryAdapter,
)
from tests.fakes.email_test import FakeEmailTestAdapter
from tests.fakes.emergency_closing_log import InMemoryEmergencyClosingLogAdapter
from tests.fakes.equity_readings import EquityReadingStore, InMemoryEquityReadingRepositoryAdapter
from tests.fakes.equity_snapshots import EquitySnapshotStore, InMemoryEquitySnapshotRepositoryAdapter
from tests.fakes.exchange import FakeExchangeAdapter
from tests.fakes.exit_plan_repository import ExitPlanStore, InMemoryExitPlanRepositoryAdapter
from tests.fakes.flow_forecasts import InMemoryFlowForecastsAdapter
from tests.fakes.flow_history import HistoryStore, InMemoryFlowHistoryAdapter
from tests.fakes.flow_ledger import InMemoryFlowLedgerAdapter
from tests.fakes.flow_openings import InMemoryFlowOpeningsAdapter
from tests.fakes.flow_operations import InMemoryFlowOperationsAdapter
from tests.fakes.flow_protection_levels import InMemoryFlowProtectionLevelsAdapter
from tests.fakes.flow_repository import (
    FlowStore,
    InMemoryAutomaticPauseAdapter,
    InMemoryFlowRepositoryAdapter,
    InMemoryFlowTimingAdapter,
)
from tests.fakes.flow_status import FakeFlowStatusAdapter
from tests.fakes.flow_universe_repository import InMemoryFlowUniverseRepositoryAdapter
from tests.fakes.flow_waiting_orders import InMemoryFlowWaitingOrdersAdapter
from tests.fakes.forecast_repository import InMemoryForecastRepositoryAdapter
from tests.fakes.funding_rate import FakeFundingRateAdapter
from tests.fakes.key_expiries import (
    InMemoryKeyExpiriesAdapter,
    InMemoryKeyExpiryNoticeRepositoryAdapter,
    KeyExpiryNoticeStore,
)
from tests.fakes.ledger_recording import FakeLedgerRecordingAdapter
from tests.fakes.link_code_repository import (
    InMemoryLinkCodeLookupAdapter,
    InMemoryLinkCodeRepositoryAdapter,
    LinkCodeStore,
)
from tests.fakes.linked_chat_repository import (
    InMemoryLinkedChatLookupAdapter,
    InMemoryLinkedChatRepositoryAdapter,
    LinkedChatStore,
)
from tests.fakes.mailer import FakeMailerAdapter
from tests.fakes.markets import FakeMarketsAdapter
from tests.fakes.messenger import FakeMessengerAdapter
from tests.fakes.model_catalog import InMemoryModelCatalogAdapter
from tests.fakes.model_cutoff_repository import InMemoryModelCutoffRepositoryAdapter, ModelCutoffStore
from tests.fakes.notification_email_repository import (
    InMemoryNotificationEmailRepositoryAdapter,
    NotificationEmailStore,
)
from tests.fakes.notification_inbox import InboxStore, InMemoryNotificationInboxAdapter
from tests.fakes.notification_link import FakeNotificationLinkAdapter
from tests.fakes.notified_flows import InMemoryNotifiedFlowsAdapter
from tests.fakes.on_demand_cycles import FakeOnDemandCycleAdapter
from tests.fakes.openings_suspension import InMemoryOpeningsSuspensionAdapter
from tests.fakes.order_exchange import FakeOrderExchangeAdapter
from tests.fakes.order_repository import InMemoryOrderRepositoryAdapter
from tests.fakes.outbox import InMemoryOutboxAdapter
from tests.fakes.past_decisions import InMemoryPastDecisionsAdapter
from tests.fakes.pause import FakePauseAdapter
from tests.fakes.platform_orders import InMemoryPlatformOrdersAdapter
from tests.fakes.position_closing import FakePositionClosingAdapter
from tests.fakes.protection_exchange import FakeProtectionExchangeAdapter
from tests.fakes.protection_repository import InMemoryProtectionRepositoryAdapter, ProtectionStore
from tests.fakes.provider_keys import (
    FakeProviderKeySealerAdapter,
    InMemoryProviderKeyRepositoryAdapter,
    ProviderKeyStore,
    ProviderKeyVault,
)
from tests.fakes.reconciliation_repository import InMemoryReconciliationRepositoryAdapter
from tests.fakes.running_cycle import FakeRunningCycleAdapter
from tests.fakes.running_verifications import InMemoryRunningVerificationsAdapter
from tests.fakes.simulated_exchange import (
    SIMULATED,
    SIMULATION_SLIPPAGE,
    InMemorySimulatedExchangeAdapter,
    SimulatedExchangeStore,
)
from tests.fakes.source_credentials import (
    FakeSourceSecretsOpenerAdapter,
    FakeSourceSecretsSealerAdapter,
    InMemorySourceCredentialsRepositoryAdapter,
    SourceCredentialsStore,
    SourceSecretsVault,
)
from tests.fakes.source_trials import FakeSourceTrialAdapter
from tests.fakes.tenant_repository import InMemoryTenantRepositoryAdapter
from tests.fakes.traded_range import FakeTradedRangeAdapter
from tests.fakes.trial_repository import InMemoryTrialRepositoryAdapter, TrialStore
from tests.fakes.universe_markets import FakeUniverseMarketsAdapter
from tests.fakes.verification import FakeVerificationAdapter
from tests.fakes.verification_run_repository import InMemoryVerificationRunRepositoryAdapter
from tests.fakes.waiting_order_runs import FakeWorkerWaitingOrdersAdapter
from tests.fakes.waiting_orders import InMemoryWaitingOrderRepositoryAdapter, WaitingOrderStore
from tests.fakes.watched_positions import InMemoryWatchedPositionsAdapter, WatchedPositionStore
from tests.support.activity import an_activity
from tests.support.credentials import hyperliquid_credentials
from tests.support.directory import Directory
from tests.support.exchange_connections import connection_of
from tests.support.mail_servers import MailServers
from tests.support.model_catalog import PLATFORM_MODELS
from tests.support.notifications import notification_inbox, notification_routes
from tests.support.openings import OpeningRegister
from tests.support.procedure_orders import procedure_orders
from tests.support.retries import unlimited_retry
from tests.support.shared_assets import alignment
from tests.support.source_selections import platform_systems
from tests.support.waiting_orders import WaitingOrdersWorker

HYPERLIQUID = "Hyperliquid"
STARTED_AT = datetime(2026, 11, 10, 11, 59, 59, tzinfo=UTC)


def no_cycle_run_of(_tenant_id: TenantId) -> CycleRun:
    """A worker that composes no cycle: every instant asked for is already taken."""
    return lambda _command: None


def new_credentials() -> Credentials:
    return hyperliquid_credentials(account_address=f"0x{token_hex(20)}", secret_key=f"0x{token_hex(32)}")


class Platform:
    alerts: AlertStore
    inbox: InboxStore
    key_vault: ProviderKeyVault
    source_vault: SourceSecretsVault
    issued: list[Credentials]
    # The simulated exchange, with the accounts of every tenant, offered only where a scenario offers it; it reads the
    # market of the order exchange, as the real one reads Hyperliquid mainnet (R6.3.2).
    simulated: SimulatedExchangeStore | None = None
    # What the simulated exchange moves a price by where no order book prices the order (R6.3.2, R6.3.3).
    simulation_slippage: Slippage = SIMULATION_SLIPPAGE

    def __init__(self) -> None:
        self.directory = Directory()
        self.tenants = InMemoryTenantRepositoryAdapter()
        self.accounts = AccountStore()
        self.exchanges = {HYPERLIQUID: FakeExchangeAdapter()}
        self.vault: SealedVault = {}
        self.worker_reachable = True
        # The exchange of the orders and the real trades the simulated one executes its orders at limit on (R6.3.4),
        # and the real funding rates it pays its positions with (R6.3.5).
        self.order_exchange, self.real_trades, self.funding_rates = (
            FakeOrderExchangeAdapter(),
            FakeTradedRangeAdapter(),
            FakeFundingRateAdapter(),
        )
        self.orders: dict[TenantId, InMemoryOrderRepositoryAdapter] = {}
        self.slippage = Slippage.default()
        self.runs: dict[TenantId, InMemoryVerificationRunRepositoryAdapter] = {}
        # The keys of the AI providers and the credentials of the adapters of the sources, with what their private key
        # would open (R4.1.2).
        self.provider_keys, self.source_credentials = ProviderKeyStore(), SourceCredentialsStore()
        self.key_vault, self.source_vault = {}, {}
        # The flows of every tenant, and their trials, apart from them (R4.2.1).
        self.flows, self.trials, self.model_cutoffs = FlowStore(), TrialStore(), cast("ModelCutoffStore", {})
        # The verifications in progress, by account and asset: what the database locks while one runs (ADR 0079).
        self.running_verifications: set[tuple[UUID, str]] = set()
        # The markets of the exchanges, and the adapters of the sources, the same in the API and in the worker
        # (R4.1.1): FlowCycles puts its own. The market data of the automatic universes, the same exchange for the
        # simulated one (R7.2.4).
        self.markets, self.source_systems, self.universe_markets = (
            {HYPERLIQUID: FakeMarketsAdapter()},
            platform_systems(),
            FakeUniverseMarketsAdapter(),
        )
        self.model_catalog: ModelCatalog = PLATFORM_MODELS
        self.link_codes: LinkCodeStore = {}
        self.chats: LinkedChatStore = {}
        self.messenger = FakeMessengerAdapter()
        self.emails: NotificationEmailStore = {}
        self.channel_preferences: ChannelPreferencesStore = {}
        self.mail_servers = MailServers()
        self.mailer = FakeMailerAdapter()
        # No dashboard to lead to unless a test names one (ADR destinazioni-delle-notifiche-nella-dashboard).
        self.links = FakeNotificationLinkAdapter(dashboard=False)
        # The state of the flows the notifications close with: none unless a test sets it (R3.5.4).
        self.flow_status = FakeFlowStatusAdapter()
        # The worker of the outbox is up: a notification is delivered as soon as it is queued.
        self.outbox = InMemoryOutboxAdapter()
        self.outbox.process(
            DeliverOutboxMessageUseCase(self.messenger, self.mailer, self.mail_servers.access_of).execute
        )
        self.bot_username: str | None = None
        self.activity_reader = FakeActivityReaderAdapter()
        # What the API reads of the accounts through the worker, and the orders the platform recorded (R1.6.1), with
        # what its process remembers of each reading: nothing unless a test gives the memory a validity (ADR
        # cache-delle-letture-del-conto-come-decorator-in-memoria).
        self.account_activity, self.remembered_readings = FakeAccountActivityAdapter(), RememberedReadings()
        self.account_activity.unread = self.reading_on_exchange
        self.account_transfers = FakeAccountTransfersAdapter()
        # The stop loss and take profit on the exchange and those the platform recorded (R3.1.2), and the positions it
        # watches for the stop that follows the price (R5.5.1).
        self.protection_exchange = FakeProtectionExchangeAdapter()
        # The orders at limit waiting on the exchange, which the platform remembers until they are concluded (R1.5.6).
        # One lock per account, apart from the flows: who follows its orders at limit and who reconciles it never work
        # on it together.
        self.protections, self.watched_positions, self.waiting_orders, self.account_locks = (
            ProtectionStore(),
            WatchedPositionStore(),
            WaitingOrderStore(self.flow_name_of),
            InMemoryAccountReconciliationLockAdapter(),
        )
        # The orders every tenant recorded are those the ledger reads, as the real adapter reads them from the table.
        self.platform_orders = InMemoryPlatformOrdersAdapter(
            self.protections,
            lambda: [order for orders in self.orders.values() for order in orders.orders],
            self.waiting_orders,
        )
        self.ledger = InMemoryFlowLedgerAdapter()
        self.now = STARTED_AT
        self.running_cycles = FakeRunningCycleAdapter(lambda: len(self.order_exchange.sent))
        self.closed_positions = ClosedPositionStore()
        self.exit_plans = ExitPlanStore()
        self.cycles = InMemoryCycleRepositoryAdapter()
        self.equity_snapshots, self.equity_readings = EquitySnapshotStore(), EquityReadingStore()
        self.histories: dict[TenantId, InMemoryFlowHistoryAdapter] = {}
        # The readings of the accounts and the alarms on their balance, as the cycles of the worker leave them.
        self.readings = InMemoryReconciliationRepositoryAdapter()
        self.forecasts: dict[TenantId, InMemoryForecastRepositoryAdapter] = {}
        # The cycles the worker runs on request, with its clock: none until a scenario composes them (FlowCycles). The
        # openings of credentials and keys the worker records, at the instant of its clock, which the register reads
        # without moving it (Bug 179); and the credentials the exchange issued, which the register never holds.
        self.worker_clock, self.openings, self.issued = (
            FakeClockAdapter(STARTED_AT),
            OpeningRegister(lambda: self.worker_clock.current),
            [],
        )
        self.cycle_run_of: Callable[[TenantId], CycleRun] = no_cycle_run_of
        # The emergency closings of every tenant, as their record keeps them (R3.2.3).
        self.emergency_closings: list[EmergencyClosing] = []
        # The alerts of every tenant, opened by the worker and read by the API (R6.2.3), and the bell of every tenant,
        # where the worker keeps each notification and the API reads it (R6.2.1), and the thresholds of the expiries of
        # the keys already told (R6.2.2); the most messages of an agent a tenant receives in an hour, as an installation
        # without the setting (R6.6.2).
        self.alerts, self.inbox, self.key_expiry_notices, self.agent_message_limit = (
            {},
            {},
            KeyExpiryNoticeStore(),
            AgentMessageLimit.default(),
        )
        # One exchange behind both ports: what the orders open is what the readings show.
        self.hyperliquid.trades_on(self.order_exchange)

    def quota_prices(self, simulated: Mapping[str, object] = frozendict({})) -> QuotaPrices:
        """The market of each exchange as bootstrap gives it to the reading of the accounts: the simulated one reads
        the real market."""
        markets = self.markets[HYPERLIQUID]
        return QuotaPrices(self.ledger, {HYPERLIQUID: markets, **dict.fromkeys(simulated, markets)})

    def offers_simulated_exchange(self) -> SimulatedExchangeStore:
        if self.simulated is None:
            self.simulated = SimulatedExchangeStore(now=self.now)
        return self.simulated

    def simulated_exchanges(self, tenant_id: TenantId) -> dict[str, InMemorySimulatedExchangeAdapter]:
        """The simulated exchange on the accounts of the tenant, as bootstrap composes it, when it is offered."""
        if self.simulated is None:
            return {}
        engine = SimulatedExecution(self.simulation_slippage)
        return {SIMULATED: InMemorySimulatedExchangeAdapter(self.simulated, tenant_id, engine)}

    def order_connections(self, tenant_id: TenantId) -> dict[str, ExchangeConnection]:
        simulated = {
            name: ExchangeConnection(self.order_exchange, adapter, adapter)
            for name, adapter in self.simulated_exchanges(tenant_id).items()
        }
        return {HYPERLIQUID: connection_of(self.order_exchange, self.protection_exchange), **simulated}

    @property
    def hyperliquid(self) -> FakeExchangeAdapter:
        return self.exchanges[HYPERLIQUID]

    def user_id_of(self, user: str) -> UserId:
        return UserId(self.directory.person(user).object_id)

    def tenant_of(self, user: str) -> TenantId:
        command = ResolveTenantCommand(self.user_id_of(user))
        return ResolveTenantUseCase(self.tenants).execute(command)

    def accounts_of(self, user: str) -> list[Account]:
        return self.accounts.of(self.tenant_of(user))

    def accepted_credentials(self) -> Credentials:
        credentials = new_credentials()
        self.hyperliquid.accept(credentials)
        self.issued.append(credentials)
        return credentials

    def register_account(self, user: str, command: RegisterAccountCommand) -> AccountRegistration:
        return self.use_cases_of(user).register_account.execute(command)

    def for_tenant(self, tenant_id: TenantId) -> TenantUseCases:
        """What bootstrap.for_tenant does, on the fake adapters."""
        account_state = FakeAccountStateAdapter(lambda: self.worker_for(tenant_id).read_exchange_state)
        position_closing = FakePositionClosingAdapter(lambda: self.worker_for(tenant_id).close_exchange_position)
        verification = FakeVerificationAdapter(lambda: self.worker_for(tenant_id).run_exchange_verification)
        on_demand_cycles = FakeOnDemandCycleAdapter(
            lambda flow_id: self.worker_for(tenant_id).run_cycle_on_demand.execute(RunCycleOnDemandCommand(flow_id))
        )
        source_trials = FakeSourceTrialAdapter(self.worker_for(tenant_id).try_source_adapter.execute)
        account_state.reachable = position_closing.reachable = verification.reachable = self.worker_reachable
        on_demand_cycles.reachable = source_trials.reachable = self.worker_reachable
        accounts = InMemoryAccountRepositoryAdapter(self.accounts, tenant_id)
        account_activity = self.remembered_readings.decorate(self.account_activity, tenant_id)
        provider_keys = InMemoryProviderKeyRepositoryAdapter(self.provider_keys, tenant_id)
        flows = InMemoryFlowRepositoryAdapter(self.flows, tenant_id)
        flow_positions = CloseFlowPositionUseCase(position_closing)
        closed_positions = InMemoryClosedPositionRepositoryAdapter(self.closed_positions, tenant_id)
        flow_openings = InMemoryFlowOpeningsAdapter(self.orders_of(tenant_id))
        # The API hands its notifications to the worker, which holds the bot (ADR 0070).
        closing_notice = NotifyPositionClosedUseCase(
            NotifyFlowEventUseCase(self.worker_for(tenant_id).notify, self.flow_status), HYPERLIQUID_SETTLEMENT_CURRENCY
        )
        exit_plans = InMemoryExitPlanRepositoryAdapter(self.exit_plans, tenant_id)
        waiting_orders = FakeWorkerWaitingOrdersAdapter(lambda: self.worker_for(tenant_id).follow_waiting_orders)
        waiting_orders.reachable = self.worker_reachable
        closing_ports = ClosingPorts(
            self.running_cycles,
            flow_positions,
            flow_openings,
            closed_positions,
            closing_notice,
            exit_plans,
            waiting_orders,
        )
        sources = ListSourcesUseCase(self.source_systems)
        source_credentials = InMemorySourceCredentialsRepositoryAdapter(self.source_credentials, tenant_id)
        simulated = self.simulated_exchanges(tenant_id)
        ledger_recording = FakeLedgerRecordingAdapter(
            RecordAccountExecutionsUseCase(
                flows, self.account_activity, self.platform_orders, self.ledger, self.account_activity
            )
        )
        ports = TenantPorts(
            accounts=accounts,
            account_waiting_orders=InMemoryWaitingOrderRepositoryAdapter(self.waiting_orders, tenant_id),
            allocated_capital=flows,
            sealer=self.sealer_of(tenant_id),
            exchanges={**self.exchanges, **simulated},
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
                QuotaClosings(ledger_recording, self.ledger),
            ),
            verification=verification,
            sources=sources,
            source_credentials=source_credentials,
            source_secrets_sealer=FakeSourceSecretsSealerAdapter(tenant_id, self.source_vault),
            source_trials=source_trials,
            provider_keys=provider_keys,
            provider_key_sealer=FakeProviderKeySealerAdapter(tenant_id, self.key_vault),
            provider_key_usage=flows,
            model_catalogs={"models": InMemoryModelCatalogAdapter(self.model_catalog)},
            flows=flows,
            running_verifications=InMemoryRunningVerificationsAdapter(self.running_verifications),
            flow_checks=FlowChecks(
                accounts=FlowAccountPorts(accounts, account_activity, self.ledger),
                markets={**self.markets, **dict.fromkeys(simulated, self.markets[HYPERLIQUID])},
                models=SelectModelUseCase({"models": InMemoryModelCatalogAdapter(self.model_catalog)}, provider_keys),
                sources=SelectSourceUseCase(sources, source_credentials),
                strategy_sources=SelectStrategySourcesUseCase(
                    sources, SelectSourceUseCase(sources, source_credentials)
                ),
            ),
            flow_positions=flow_positions,
            closing_ports=closing_ports,
            account_removal=AccountRemovalPorts(account_state, accounts),
            account_activity=account_activity,
            account_transfers=self.account_transfers,
            flow_ledger=self.ledger,
            ledger_recording=ledger_recording,
            on_demand_cycles=on_demand_cycles,
            flow_operations=InMemoryFlowOperationsAdapter(
                self.ledger,
                lambda: [account.id.value for account in accounts.list()],
                lambda: {flow.id: flow.name.value for flow in self.flows.flows},
            ),
            link_codes=InMemoryLinkCodeRepositoryAdapter(self.link_codes, tenant_id),
            bot_identity=FakeBotIdentityAdapter(self.bot_username),
            linked_chats=InMemoryLinkedChatRepositoryAdapter(self.chats, tenant_id),
            notifier=self.worker_for(tenant_id).notify,
            flow_status=self.flow_status,
            notification_emails=InMemoryNotificationEmailRepositoryAdapter(self.emails, tenant_id),
            mail_servers=self.mail_servers.repository(tenant_id),
            mail_password_sealer=self.mail_servers.sealer(tenant_id),
            email_tests=FakeEmailTestAdapter(self.worker_for(tenant_id).send_test_email.execute),
            channel_preferences=InMemoryChannelPreferencesRepositoryAdapter(self.channel_preferences, tenant_id),
            notified_flows=InMemoryNotifiedFlowsAdapter(self.flows, tenant_id),
            clock=lambda: self.now,
            closed_positions=closed_positions,
            exit_plans=exit_plans,
            protection_levels=InMemoryFlowProtectionLevelsAdapter(self.protections, tenant_id),
            watched_positions=InMemoryWatchedPositionsAdapter(self.watched_positions, self.flows, tenant_id),
            waiting_orders=InMemoryFlowWaitingOrdersAdapter(self.waiting_orders, tenant_id),
            cycle_history=InMemoryCycleHistoryAdapter(self.cycles, self.flows, tenant_id),
            decision_history=InMemoryCycleHistoryAdapter(self.cycles, self.flows, tenant_id),
            flow_directory=flows,
            flow_summaries=ListFlowSummariesUseCase(flows, accounts, InMemoryFlowTimingAdapter(self.flows, tenant_id)),
            flow_timing=InMemoryFlowTimingAdapter(self.flows, tenant_id),
            past_decisions=InMemoryPastDecisionsAdapter(self.cycles, self.orders_of(tenant_id), self.closed_positions),
            equity_snapshots=InMemoryEquitySnapshotRepositoryAdapter(self.equity_snapshots, tenant_id),
            equity_readings=InMemoryEquityReadingRepositoryAdapter(self.equity_readings, tenant_id),
            openings_suspensions=InMemoryOpeningsSuspensionAdapter(self.flows, tenant_id),
            flow_forecasts=InMemoryFlowForecastsAdapter(self.forecasts_of(tenant_id)),
            historical_cycles=self.history_of(tenant_id),
            historical_closed_positions=self.history_of(tenant_id),
            historical_orders=self.history_of(tenant_id),
            reconciliation=self.readings,
            account_thresholds=accounts,
            account_names=accounts,
            automatic_pause=InMemoryAutomaticPauseAdapter(self.flows, tenant_id),
            emergency_closings=InMemoryEmergencyClosingLogAdapter(self.emergency_closings, tenant_id),
            alerts=self.alerts_of(tenant_id),
            alert_resolution=self.alerts_of(tenant_id),
            notification_inbox=self.inbox_of(tenant_id),
            agent_message_limit=self.agent_message_limit,
            environment="dev",
            settlement_currency=HYPERLIQUID_SETTLEMENT_CURRENCY,
            flow_universes=InMemoryFlowUniverseRepositoryAdapter(self.flows, tenant_id),
            trials=InMemoryTrialRepositoryAdapter(self.trials, tenant_id),
            model_descriptions=FindModelUseCase({"models": InMemoryModelCatalogAdapter(self.model_catalog)}),
            model_cutoffs=InMemoryModelCutoffRepositoryAdapter(self.model_cutoffs, tenant_id),
            universe_markets={
                **dict.fromkeys(self.markets, self.universe_markets),
                **dict.fromkeys(simulated, self.universe_markets),
            },
        )
        return TenantUseCases.on(tenant_id, ports)

    def reading_on_exchange(self, account_id: UUID) -> AccountActivity:
        """What the worker reads of an account no test set a reading for: its balance on the exchange, as the worker
        reads it for the API (ADR 0044)."""
        if not self.worker_reachable:
            raise FlowExchangeUnavailableError
        account = next((each for each in self.accounts.accounts if each.id.value == account_id), None)
        if account is None:
            return an_activity()
        state = self.worker_for(account.tenant_id).read_exchange_state.execute(ReadExchangeStateCommand(account.id))
        return an_activity(balance=state.balance.amount, available_margin=state.available_margin.amount)

    def alerts_of(self, tenant_id: TenantId) -> InMemoryAlertRepositoryAdapter:
        """The alerts of the tenant: each tenant reads its own, as with row level security."""
        return InMemoryAlertRepositoryAdapter(self.alerts, tenant_id, lambda: self.now)

    def inbox_of(self, tenant_id: TenantId) -> InMemoryNotificationInboxAdapter:
        """The bell of the tenant: each tenant reads its own, as with row level security (R6.2.1)."""
        return InMemoryNotificationInboxAdapter(self.inbox, tenant_id, lambda: self.now)

    def history_of(self, tenant_id: TenantId) -> InMemoryFlowHistoryAdapter:
        """The histories of the tenant: each tenant reads its own store, as row level security does (R2.5.1)."""
        return self.histories.setdefault(tenant_id, InMemoryFlowHistoryAdapter(HistoryStore()))

    def forecasts_of(self, tenant_id: TenantId) -> InMemoryForecastRepositoryAdapter:
        """The forecasts the flows of the tenant recorded: each tenant reads its own, as row level security does."""
        return self.forecasts.setdefault(tenant_id, InMemoryForecastRepositoryAdapter())

    def worker_for(self, tenant_id: TenantId) -> WorkerUseCases:
        """What the worker builds for a request of the API, with the opener only it holds."""
        accounts = InMemoryAccountRepositoryAdapter(self.accounts, tenant_id)
        opener = self.credential_opener()
        access = OpenTradingAccessUseCase(accounts, opener)
        order_exchanges = self.order_connections(tenant_id)
        orders = self.orders_of(tenant_id)
        simulated = self.simulated_exchanges(tenant_id)
        read_exchange_state = ReadExchangeStateUseCase(accounts, opener, {**self.exchanges, **simulated})
        close_exchange_position = CloseExchangePositionUseCase(
            access,
            order_exchanges,
            orders,
            self.slippage,
            self.cancel_protections(tenant_id),
            self.shared_assets(tenant_id),
            alignment(
                self.order_connections(tenant_id),
                InMemoryProtectionRepositoryAdapter(self.protections, tenant_id),
                self.shared_assets(tenant_id),
            ),
            unlimited_retry(FakePauseAdapter()),
        )
        open_position = OpenPositionUseCase(access, order_exchanges, orders, self.slippage)
        return WorkerUseCases(
            follow_waiting_orders=self.waiting_orders_of(tenant_id),
            read_exchange_state=read_exchange_state,
            close_exchange_position=close_exchange_position,
            run_exchange_verification=RunExchangeVerificationUseCase(
                VerificationReadings(
                    ReadAccountForVerificationUseCase(accounts, opener, self.exchanges),
                    InMemoryFlowRepositoryAdapter(self.flows, tenant_id),
                ),
                procedure_orders(open_position, close_exchange_position, ReadMarketUseCase(access, order_exchanges)),
                self.runs_of(tenant_id),
                "dev",
                lambda: STARTED_AT,
            ),
            notify=self.notify_for(tenant_id),
            send_test_email=SendTestEmailUseCase(
                InMemoryNotificationEmailRepositoryAdapter(self.emails, tenant_id),
                self.mail_servers.access_of(tenant_id),
                self.mailer,
            ),
            read_account_activity=ReadAccountActivityUseCase(
                accounts, opener, {HYPERLIQUID: self.activity_reader, **simulated}, self.quota_prices(simulated)
            ),
            read_account_transfers=ReadAccountTransfersUseCase(
                accounts, opener, {HYPERLIQUID: self.activity_reader, **simulated}
            ),
            record_account_executions=RecordAccountExecutionsUseCase(
                InMemoryFlowRepositoryAdapter(self.flows, tenant_id),
                ReadAccountExecutionsUseCase(accounts, opener, {HYPERLIQUID: self.activity_reader, **simulated}),
                self.platform_orders,
                self.ledger,
                ReadAccountActivityUseCase(
                    accounts, opener, {HYPERLIQUID: self.activity_reader, **simulated}, self.quota_prices(simulated)
                ),
            ),
            run_cycle_on_demand=RunCycleOnDemandUseCase(
                InMemoryFlowRepositoryAdapter(self.flows, tenant_id),
                InMemoryFlowTimingAdapter(self.flows, tenant_id),
                self.worker_clock,
                self.cycle_run_of(tenant_id),
            ),
            try_source_adapter=TrySourceAdapterUseCase(
                self.source_systems,
                self.forecasts_of(tenant_id),
                OpenSourceCredentialsUseCase(
                    InMemorySourceCredentialsRepositoryAdapter(self.source_credentials, tenant_id),
                    FakeSourceSecretsOpenerAdapter(self.source_vault),
                ),
                TrialServices(
                    ThreadPoolConcurrentCallsAdapter(),
                    ThreadPoolParallelReadsAdapter(),
                    self.worker_clock,
                    DEFAULT_CYCLE_INTERVAL,
                ),
            ),
        )

    def notify_for(self, tenant_id: TenantId) -> NotifyUseCase:
        """What the worker composes to queue the notifications of a tenant on the channels it chose (R3.5.3)."""
        return NotifyUseCase(
            InMemoryLinkedChatRepositoryAdapter(self.chats, tenant_id),
            InMemoryNotificationEmailRepositoryAdapter(self.emails, tenant_id),
            self.mail_servers.repository(tenant_id),
            self.outbox,
            notification_routes(tenant_id, self.channel_preferences, self.links),
            notification_inbox(tenant_id, self.inbox, self.worker_clock),
        )

    def check_key_expiries(self, tenant_id: TenantId) -> None:
        """What the daily check of the worker runs for a tenant, on its clock (R6.2.2): bootstrap.check_key_expiries."""
        keys = InMemoryKeyExpiriesAdapter(
            self.accounts, self.provider_keys, self.flows, tenant_id, self.source_credentials
        )
        notify, alerts = self.notify_for(tenant_id), self.alerts_of(tenant_id)
        notices = InMemoryKeyExpiryNoticeRepositoryAdapter(self.key_expiry_notices, tenant_id)
        CheckKeyExpiriesUseCase(keys, notices, alerts, notify, self.worker_clock).execute()
        flows = InMemoryFlowRepositoryAdapter(self.flows, tenant_id)
        pause = PauseAffectedFlowsUseCase(
            flows,
            InMemoryAutomaticPauseAdapter(self.flows, tenant_id),
            NotifyFlowPausedUseCase(NotifyFlowEventUseCase(notify, self.flow_status), alerts),
        )
        PauseFlowsOnExpiredKeysUseCase(keys, flows, pause, self.worker_clock).execute(PauseFlowsOnExpiredKeysCommand())

    @cached_property
    def asset_locks(self) -> InMemoryAssetOrdersExclusionAdapter:
        return InMemoryAssetOrdersExclusionAdapter()

    def shared_assets(self, tenant_id: TenantId) -> SharedAssets:
        """The assets the flows of a tenant share, as the worker composes them (bootstrap.shared_assets_of)."""
        accounts = InMemoryAccountRepositoryAdapter(self.accounts, tenant_id)
        opener = self.credential_opener()
        simulated = self.simulated_exchanges(tenant_id)
        flows = InMemoryFlowRepositoryAdapter(self.flows, tenant_id)
        recording = RecordAccountExecutionsUseCase(
            flows,
            ReadAccountExecutionsUseCase(accounts, opener, {HYPERLIQUID: self.activity_reader, **simulated}),
            self.platform_orders,
            self.ledger,
            ReadAccountActivityUseCase(
                accounts, opener, {HYPERLIQUID: self.activity_reader, **simulated}, self.quota_prices(simulated)
            ),
        )
        return SharedAssets(
            ReadAssetShareUseCase(flows, recording, self.ledger),
            self.asset_locks,
            ReadAssetQuotasUseCase(flows, recording, self.ledger),
            CloseOffsetQuotasUseCase(flows, recording, self.ledger, lambda: self.now),
        )

    def cancel_protections(self, tenant_id: TenantId) -> CancelProtectionsUseCase:
        """What the worker runs after every closing: the protections of the position leave the exchange (R3.1.2)."""
        access = OpenTradingAccessUseCase(
            InMemoryAccountRepositoryAdapter(self.accounts, tenant_id), self.credential_opener()
        )
        protections = InMemoryProtectionRepositoryAdapter(self.protections, tenant_id)
        return CancelProtectionsUseCase(access, self.order_connections(tenant_id), protections)

    def link_chat(self) -> LinkChatUseCase:
        """What the bot of the worker runs for every message it receives."""
        return LinkChatUseCase(
            InMemoryLinkCodeLookupAdapter(self.link_codes),
            lambda tenant_id: LinkStores(
                InMemoryLinkCodeRepositoryAdapter(self.link_codes, tenant_id),
                InMemoryLinkedChatRepositoryAdapter(self.chats, tenant_id),
            ),
            self.messenger,
            lambda: self.now,
        )

    def bot_receives(self, chat_id: ChatId, text: str) -> None:
        """One round of the bot of the worker with this message waiting for it."""
        inbox = FakeBotInboxAdapter()
        inbox.waiting = [BotMessage(chat_id, text)]
        test_notification = SendTestNotificationUseCase(
            InMemoryLinkedChatLookupAdapter(self.chats),
            self.notify_for,
            self.messenger,
        )
        AnswerBotMessagesUseCase(inbox, self.link_chat(), test_notification).execute()

    def flow_name_of(self, flow_id: UUID) -> str | None:
        """The name of a flow, as the notices of its orders concluded read it."""
        return next((flow.name.value for flow in self.flows.flows if flow.id.value == flow_id), None)

    def waiting_orders_of(self, tenant_id: TenantId) -> FollowWaitingOrdersUseCase:
        """Who follows the orders at limit of a tenant still waiting, as the worker composes it for the periodic check,
        for the cycles and for the events of the API: what it concludes is told at once (R1.5.6, ADR
        ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti)."""
        accounts = InMemoryAccountRepositoryAdapter(self.accounts, tenant_id)
        flows = InMemoryFlowRepositoryAdapter(self.flows, tenant_id)
        notify_flow = NotifyFlowEventUseCase(self.notify_for(tenant_id), self.flow_status)
        worker = WaitingOrdersWorker(
            OpenTradingAccessUseCase(accounts, self.credential_opener()),
            self.order_connections(tenant_id),
            self.orders_of(tenant_id),
            InMemoryProtectionRepositoryAdapter(self.protections, tenant_id),
            InMemoryWaitingOrderRepositoryAdapter(self.waiting_orders, tenant_id),
            self.slippage,
            self.worker_clock,
            self.account_locks,
            self.shared_assets(tenant_id),
        )
        return worker.follow_with(
            FlowOrderFollowers(
                NotifyOrderRejectedUseCase(notify_flow),
                NotifyPositionOpenedUseCase(notify_flow, HYPERLIQUID_SETTLEMENT_CURRENCY),
                RecordFlowClosingUseCase(
                    flows,
                    InMemoryFlowOpeningsAdapter(self.orders_of(tenant_id)),
                    InMemoryClosedPositionRepositoryAdapter(self.closed_positions, tenant_id),
                    NotifyPositionClosedUseCase(notify_flow, HYPERLIQUID_SETTLEMENT_CURRENCY),
                    InMemoryExitPlanRepositoryAdapter(self.exit_plans, tenant_id),
                ),
            )
        )

    def place_waiting_orders(
        self, tenant_id: TenantId, connections: Mapping[str, ExchangeConnection]
    ) -> PlaceWaitingOrderUseCase:
        """What puts the orders at limit of a tenant on the exchange and remembers them, on the clock of the worker."""
        return PlaceWaitingOrderUseCase(
            connections,
            InMemoryWaitingOrderRepositoryAdapter(self.waiting_orders, tenant_id),
            self.orders_of(tenant_id),
            self.slippage,
            self.worker_clock,
        )

    def orders_of(self, tenant_id: TenantId) -> InMemoryOrderRepositoryAdapter:
        return self.orders.setdefault(tenant_id, InMemoryOrderRepositoryAdapter())

    def runs_of(self, tenant_id: TenantId) -> InMemoryVerificationRunRepositoryAdapter:
        return self.runs.setdefault(tenant_id, InMemoryVerificationRunRepositoryAdapter(self.running_verifications))

    def use_cases_of(self, user: str) -> TenantUseCases:
        return self.for_tenant(self.tenant_of(user))

    def sealer_of(self, tenant_id: TenantId) -> FakeCredentialSealerAdapter:
        return FakeCredentialSealerAdapter(tenant_id, self.vault)

    def credential_opener(self) -> FakeCredentialOpenerAdapter:
        """What the worker opens the credentials of the accounts with: the fake opener of the fake sealer, writing the
        register of the openings on the clock of the worker (Bug 179).
        """
        return FakeCredentialOpenerAdapter(self.vault, self.openings)

    def uses_credentials(self, account: Account, credentials: Credentials) -> bool:
        """The fake seal is deterministic: sealing the same credentials again gives the saved text."""
        return account.credentials == self.sealer_of(account.tenant_id).seal(account.id, credentials)

    def account_named(self, user: str, name: str) -> Account:
        return next(account for account in self.accounts_of(user) if account.name.value == name)


def registration(name: str, exchange: str, credentials: Credentials) -> RegisterAccountCommand:
    return RegisterAccountCommand(name, exchange, credentials.values)
