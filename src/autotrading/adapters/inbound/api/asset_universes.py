from collections.abc import Callable
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from autotrading.adapters.inbound.api.amounts import amount_text
from autotrading.adapters.inbound.api.tenant_use_cases import TenantUseCases
from autotrading.application.flows.preview_asset_universe import PreviewAssetUniverseCommand
from autotrading.application.flows.read_flow_universe import ReadFlowUniverseCommand
from autotrading.domain.flows.asset_universe import AssetUniverse, FlowUniverse, UniverseEntry
from autotrading.domain.flows.flow_id import FlowId


class AssetUniverseResponse(BaseModel):
    """The parameters of the automatic universe of a version: how many assets, over how many days of volume, quoted for
    how many days at least (R7.2.4)."""

    size: int
    volume_days: int
    minimum_age_days: int

    @classmethod
    def of(cls, universe: AssetUniverse | None) -> AssetUniverseResponse | None:
        """Null for a version with the list of assets."""
        return None if universe is None else cls.of_parameters(universe)

    @classmethod
    def of_parameters(cls, universe: AssetUniverse) -> AssetUniverseResponse:
        return cls(size=universe.size, volume_days=universe.volume_days, minimum_age_days=universe.minimum_age_days)


class UniverseEntryResponse(BaseModel):
    """An asset of the universe: its place, its volume in the settlement currency and its age in days."""

    rank: int
    asset: str
    volume: str
    age_days: int

    @classmethod
    def of(cls, entry: UniverseEntry) -> UniverseEntryResponse:
        return cls(rank=entry.rank, asset=entry.asset, volume=amount_text(entry.volume), age_days=entry.age_days)


class FlowUniverseResponse(BaseModel):
    """The automatic universe of a flow: the latest update and the next, null before the first cycle, with the assets in
    force and those that entered and left at the latest (R7.2.4)."""

    parameters: AssetUniverseResponse
    updated_at: datetime | None
    next_update: datetime | None
    assets: list[str]
    entered: list[str]
    exited: list[str]

    @classmethod
    def of(cls, universe: FlowUniverse) -> FlowUniverseResponse:
        update = universe.update
        return cls(
            parameters=AssetUniverseResponse.of_parameters(universe.parameters),
            updated_at=None if update is None else update.updated_at,
            next_update=universe.next_update,
            assets=[] if update is None else list(update.assets),
            entered=[] if update is None else list(update.entered),
            exited=[] if update is None else list(update.exited),
        )


def asset_universes_router(use_cases_of_request: Callable[..., TenantUseCases]) -> APIRouter:
    router = APIRouter(tags=["flussi"])

    @router.get("/accounts/{account_id}/asset-universe", responses={503: {"description": "volumi non disponibili"}})
    def preview_asset_universe(  # noqa: PLR0913 - the query of the parameters of the universe, one argument each
        account_id: UUID,
        use_cases: Annotated[TenantUseCases, Depends(use_cases_of_request)],
        *,
        size: int | None = None,
        volume_days: int | None = None,
        minimum_age_days: int | None = None,
        flow_id: UUID | None = None,
    ) -> list[UniverseEntryResponse]:
        """The universe the parameters choose today on the account, also before the flow exists; the flow being
        modified keeps its own assets in it (R7.2.4, ADR universo-automatico-degli-asset-per-volume)."""
        command = PreviewAssetUniverseCommand(
            account_id, size, volume_days, minimum_age_days, None if flow_id is None else FlowId(flow_id)
        )
        return [UniverseEntryResponse.of(entry) for entry in use_cases.preview_asset_universe.execute(command)]

    @router.get("/flows/{flow_id}/asset-universe")
    def read_flow_universe(
        flow_id: UUID, use_cases: Annotated[TenantUseCases, Depends(use_cases_of_request)]
    ) -> FlowUniverseResponse | None:
        """The automatic universe of the flow; null for a flow with the list of assets (R7.2.4)."""
        universe = use_cases.read_flow_universe.execute(ReadFlowUniverseCommand(FlowId(flow_id)))
        return None if universe is None else FlowUniverseResponse.of(universe)

    return router
