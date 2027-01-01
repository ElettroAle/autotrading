from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from autotrading.application.flows.errors import UniverseVolumesUnavailableError
from autotrading.application.flows.ports import FlowAccountDirectoryPort, UniverseMarketsPort
from autotrading.domain.flows.asset_universe import HISTORY_DAYS, AssetUniverse, UniverseEntry, utc_day


@dataclass(frozen=True, slots=True)
class UniverseMarkets:
    """Where the universe of an account is chosen: the exchange of the account and its public market data, by the name
    of the exchange (R7.2.4)."""

    directory: FlowAccountDirectoryPort
    markets: Mapping[str, UniverseMarketsPort]

    def entries(self, account_id: UUID, universe: AssetUniverse, at: datetime) -> tuple[UniverseEntry, ...]:
        """The universe of the account at the instant: the assets of the other flows are in it as any other (R1.1.10,
        R7.2.4).
        """
        market = self.markets.get(self.directory.exchange_of(account_id))
        if market is None:
            raise UniverseVolumesUnavailableError
        today = utc_day(at)
        return universe.chosen(market.histories(HISTORY_DAYS, today), today)
