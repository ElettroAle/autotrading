"""The automatic universe of the assets as the tools give it back: the fields and texts of the API (R7.2.4)."""

from dataclasses import dataclass

from autotrading.adapters.inbound.mcp.formats import amount_text, optional_instant
from autotrading.domain.flows.asset_universe import AssetUniverse, FlowUniverse, UniverseEntry


@dataclass(frozen=True)
class AssetUniverseView:
    """How many assets, over how many days of volume, quoted for how many days at least."""

    size: int
    volume_days: int
    minimum_age_days: int

    @classmethod
    def of(cls, universe: AssetUniverse) -> AssetUniverseView:
        return cls(size=universe.size, volume_days=universe.volume_days, minimum_age_days=universe.minimum_age_days)

    @classmethod
    def optional(cls, universe: AssetUniverse | None) -> AssetUniverseView | None:
        """None for a version with the list of assets."""
        return None if universe is None else cls.of(universe)


@dataclass(frozen=True)
class UniverseEntryView:
    rank: int
    asset: str
    volume: str
    age_days: int

    @classmethod
    def of(cls, entry: UniverseEntry) -> UniverseEntryView:
        return cls(rank=entry.rank, asset=entry.asset, volume=amount_text(entry.volume), age_days=entry.age_days)


@dataclass(frozen=True)
class UniverseListView:
    """The universe the parameters choose today on the account, by place."""

    entries: list[UniverseEntryView]


@dataclass(frozen=True)
class FlowUniverseView:
    """The universe of a flow: the latest update and the next, None before the first cycle, with the assets in force and
    those that entered and left at the latest; `parameters` None for a flow with the list of assets."""

    parameters: AssetUniverseView | None
    updated_at: str | None
    next_update: str | None
    assets: list[str]
    entered: list[str]
    exited: list[str]

    @classmethod
    def of(cls, universe: FlowUniverse | None) -> FlowUniverseView:
        update = None if universe is None else universe.update
        return cls(
            parameters=None if universe is None else AssetUniverseView.of(universe.parameters),
            updated_at=None if update is None else optional_instant(update.updated_at),
            next_update=None if universe is None else optional_instant(universe.next_update),
            assets=[] if update is None else list(update.assets),
            entered=[] if update is None else list(update.entered),
            exited=[] if update is None else list(update.exited),
        )
