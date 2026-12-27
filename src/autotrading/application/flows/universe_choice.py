from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from autotrading.application.flows.errors import UniverseVolumesUnavailableError
from autotrading.application.flows.ports import FlowAccountDirectoryPort, FlowRepositoryPort, UniverseMarketsPort
from autotrading.domain.flows.asset_conflict import assets_taken
from autotrading.domain.flows.asset_universe import HISTORY_DAYS, AssetUniverse, UniverseEntry, utc_day
from autotrading.domain.flows.flow_id import FlowId


@dataclass(frozen=True, slots=True)
class UniverseMarkets:
    """Where the universe of an account is chosen: the exchange of the account and its public market data, by the name
    of the exchange (R7.2.4)."""

    directory: FlowAccountDirectoryPort
    markets: Mapping[str, UniverseMarketsPort]

    def entries(
        self,
        flows: FlowRepositoryPort,
        account_id: UUID,
        universe: AssetUniverse,
        excluding: FlowId | None,
        at: datetime,
    ) -> tuple[UniverseEntry, ...]:
        """The universe of the account at the instant, without the assets of its other flows (R1.1.2, R7.2.4)."""
        market = self.markets.get(self.directory.exchange_of(account_id))
        if market is None:
            raise UniverseVolumesUnavailableError
        today = utc_day(at)
        histories = market.histories(HISTORY_DAYS, today)
        return universe.chosen(histories, assets_taken(account_id, flows.list(), excluding), today)
