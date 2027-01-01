from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from autotrading.application.flows.universe_choice import UniverseMarkets
from autotrading.domain.flows.asset_universe import AssetUniverse, UniverseEntry
from autotrading.domain.flows.flow_id import FlowId


@dataclass(frozen=True, slots=True)
class PreviewAssetUniverseCommand:
    """The account and the parameters of a universe, a parameter not given at its default. The flow being modified, if
    any, changes nothing: the assets of every flow are in the universe (R1.1.10, R7.2.4)."""

    account_id: UUID
    size: int | None = None
    volume_days: int | None = None
    minimum_age_days: int | None = None
    flow_id: FlowId | None = None


class PreviewAssetUniverseUseCase:
    """The universe the parameters choose today on the account, with place, asset, volume and age, also before the flow
    exists (R7.2.4, ADR universo-automatico-degli-asset-per-volume)."""

    def __init__(self, markets: UniverseMarkets, now: Callable[[], datetime]) -> None:
        self._markets = markets
        self._now = now

    def execute(self, command: PreviewAssetUniverseCommand) -> tuple[UniverseEntry, ...]:
        universe = AssetUniverse.of(command.size, command.volume_days, command.minimum_age_days)
        return self._markets.entries(command.account_id, universe, self._now())
