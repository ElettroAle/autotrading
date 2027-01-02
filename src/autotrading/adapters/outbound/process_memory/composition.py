import time
from collections.abc import Callable
from datetime import datetime
from decimal import Decimal

from autotrading.adapters.outbound.process_memory.account_activity import (
    ProcessMemoryAccountActivityAdapter,
    _AccountActivityStore,
)
from autotrading.adapters.outbound.process_memory.configuration import _ProcessMemorySettings
from autotrading.adapters.outbound.process_memory.cycle_notices import ProcessMemoryCycleNoticesAdapter
from autotrading.adapters.outbound.process_memory.market_data import (
    ProcessMemoryMarketDataAdapter,
    _MarketCandlesStore,
    _MarketSnapshotsStore,
)
from autotrading.adapters.outbound.process_memory.sentiment_history import (
    ProcessMemorySentimentHistoryAdapter,
    _SentimentHistoryStore,
)
from autotrading.adapters.outbound.process_memory.trial_exchange import ProcessMemoryTrialExchangeAdapter
from autotrading.adapters.outbound.process_memory.trial_market_data import (
    ProcessMemoryTrialMarketDataAdapter,
    ProcessMemoryTrialReadsAdapter,
)
from autotrading.adapters.outbound.process_memory.trial_silence import (
    ProcessMemoryTrialCycleRepositoryAdapter,
    ProcessMemoryTrialExecutionsRecorderAdapter,
    ProcessMemoryTrialForecastRepositoryAdapter,
    ProcessMemoryTrialOpeningBlockedNoticeAdapter,
    ProcessMemoryTrialOpeningReducedNoticeAdapter,
    ProcessMemoryTrialOpeningsSuspendedNoticeAdapter,
    ProcessMemoryTrialWaitingOrdersAdapter,
)
from autotrading.application.flows.ports import AccountActivityPort
from autotrading.application.sources.ports import MarketDataPort, SentimentHistoryPort
from autotrading.domain.flows.flow_configuration import FlowConfiguration
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.trial_history import TrialHistory
from autotrading.domain.orders.simulation.replay_account import ReplayAccount
from autotrading.domain.orders.slippage import Slippage
from autotrading.domain.sources.source_adapter_declaration import SourceAdapterDeclaration
from autotrading.domain.tenancy.tenant_id import TenantId

type RememberedAccountActivity = Callable[[AccountActivityPort, TenantId], ProcessMemoryAccountActivityAdapter]


def process_memory_adapters() -> RememberedAccountActivity:
    """One store for the process; for each request, the reading of the account decorated with it for its tenant."""
    store = _AccountActivityStore(_ProcessMemorySettings().account_activity_validity_seconds)

    def remembered(activity: AccountActivityPort, tenant_id: TenantId) -> ProcessMemoryAccountActivityAdapter:
        return ProcessMemoryAccountActivityAdapter(activity, tenant_id, store)

    return remembered


def process_memory_cycle_notices_adapters() -> ProcessMemoryCycleNoticesAdapter:
    """The notices of one cycle, held until it releases them: one for each cycle, so no two cycles share them (ADR
    notifiche-del-ciclo-dopo-lo-stato-registrato)."""
    return ProcessMemoryCycleNoticesAdapter()


def process_memory_market_data_adapters(
    market: MarketDataPort, clock: Callable[[], float] = time.monotonic
) -> ProcessMemoryMarketDataAdapter:
    """The market data of the exchange decorated with the stores of the process: the current values of every asset stay
    valid half a minute, so a collection asks them once (R5.5.8, ADR
    valori-correnti-del-mercato-letti-una-volta-per-raccolta); the candles stay until a new one closes, so the cycles
    that read them together ask them once (Bug 819, ADR candele-di-mercato-condivise-fra-i-cicli-concorrenti)."""
    store = _MarketSnapshotsStore(_ProcessMemorySettings().market_snapshots_validity_seconds, clock)
    return ProcessMemoryMarketDataAdapter(market, store, _MarketCandlesStore())


def process_memory_trial_exchange_adapters(
    history: TrialHistory,
    configuration: FlowConfiguration,
    subject: tuple[TenantId, FlowId],
    terms: tuple[datetime, Decimal, Decimal],
) -> ProcessMemoryTrialExchangeAdapter:
    """The exchange of one trial, from its start, with its virtual capital and its slippage."""
    since, capital, slippage_percent = terms
    account = ReplayAccount(capital, Slippage.percent(slippage_percent))
    return ProcessMemoryTrialExchangeAdapter(account, history, configuration, subject, since)


def process_memory_sentiment_history_adapters(history: SentimentHistoryPort) -> ProcessMemorySentimentHistoryAdapter:
    """The history of a sentiment provider remembered for one trial."""
    return ProcessMemorySentimentHistoryAdapter(history, _SentimentHistoryStore())


def process_memory_trial_forecast_adapters() -> ProcessMemoryTrialForecastRepositoryAdapter:
    return ProcessMemoryTrialForecastRepositoryAdapter()


def process_memory_trial_market_data_adapters(
    history: TrialHistory, clock: Callable[[], datetime], declaration: SourceAdapterDeclaration
) -> tuple[ProcessMemoryTrialMarketDataAdapter, ProcessMemoryTrialReadsAdapter]:
    """The past market of one trial as the indicators read it, and how its readings are asked."""
    return ProcessMemoryTrialMarketDataAdapter(history, clock, declaration), ProcessMemoryTrialReadsAdapter()


type TrialSilences = tuple[
    ProcessMemoryTrialOpeningsSuspendedNoticeAdapter,
    ProcessMemoryTrialOpeningReducedNoticeAdapter,
    ProcessMemoryTrialOpeningBlockedNoticeAdapter,
    ProcessMemoryTrialWaitingOrdersAdapter,
    ProcessMemoryTrialExecutionsRecorderAdapter,
    ProcessMemoryTrialCycleRepositoryAdapter,
]


def process_memory_trial_silence_adapters() -> TrialSilences:
    """What a trial does not do: no notice, no account, no record of a cycle."""
    return (
        ProcessMemoryTrialOpeningsSuspendedNoticeAdapter(),
        ProcessMemoryTrialOpeningReducedNoticeAdapter(),
        ProcessMemoryTrialOpeningBlockedNoticeAdapter(),
        ProcessMemoryTrialWaitingOrdersAdapter(),
        ProcessMemoryTrialExecutionsRecorderAdapter(),
        ProcessMemoryTrialCycleRepositoryAdapter(),
    )
