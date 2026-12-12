import time
from collections.abc import Callable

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
from autotrading.application.flows.ports import AccountActivityPort
from autotrading.application.sources.ports import MarketDataPort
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
