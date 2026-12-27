import logging
from dataclasses import dataclass
from datetime import datetime

from autotrading.application.flows.errors import UniverseNotUpdatedError, UniverseVolumesUnavailableError
from autotrading.application.flows.ports import (
    FlowRepositoryPort,
    FlowUniverseRepositoryPort,
    UniverseExitClosingPort,
    UniverseExits,
)
from autotrading.application.flows.universe_choice import UniverseMarkets
from autotrading.domain.flows.asset_universe import AssetUniverse, UniverseRefresh, UniverseUpdate, universe_due
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_id import FlowId

operations = logging.getLogger("autotrading.cycles")


@dataclass(frozen=True, slots=True)
class RefreshFlowUniverseCommand:
    flow_id: FlowId
    # The planned instant of the cycle: the update happens at it, and its orders are of that cycle.
    at: datetime


@dataclass(frozen=True, slots=True)
class UniversePorts:
    """The updates of the universes, the market data they are chosen on and the closing of the assets that leave."""

    universes: FlowUniverseRepositoryPort
    markets: UniverseMarkets
    closing: UniverseExitClosingPort


class RefreshFlowUniverseUseCase:
    """The first job of a cycle of a flow with the automatic universe: in its first cycle and in the first from each
    Monday at 00:00 UTC it chooses the universe again, closes the open positions on the assets that left it and saves it
    (R7.2.4, ADR universo-automatico-degli-asset-per-volume).

    When the market data cannot be read the previous universe stays and the cycle records why; without one before, the
    cycle does not decide.
    """

    def __init__(self, flows: FlowRepositoryPort, ports: UniversePorts) -> None:
        self._flows = flows
        self._ports = ports

    def execute(self, command: RefreshFlowUniverseCommand) -> UniverseRefresh | None:
        flow = self._flows.get(command.flow_id)
        universe = flow.configuration.asset_universe
        if universe is None or not self._due(flow, command.at):
            return None
        try:
            chosen = self._chosen(flow, universe, command.at)
        except UniverseVolumesUnavailableError as error:
            return _kept(flow, error)
        update = UniverseUpdate.following(flow.configuration.assets, chosen, command.at)
        self._close_exits(flow, update)
        self._ports.universes.add(flow, update)
        operations.info("universo aggiornato", extra={"flow_id": str(flow.id.value), "assets": len(update.assets)})
        return UniverseRefresh(update)

    def _due(self, flow: Flow, at: datetime) -> bool:
        latest = self._ports.universes.latest(flow.id)
        return universe_due(None if latest is None else latest.updated_at, at)

    def _chosen(self, flow: Flow, universe: AssetUniverse, at: datetime) -> tuple[str, ...]:
        entries = self._ports.markets.entries(self._flows, flow.assigned_account_id, universe, flow.id, at)
        return tuple(entry.asset for entry in entries)

    def _close_exits(self, flow: Flow, update: UniverseUpdate) -> None:
        if not update.exited:
            return
        exits = UniverseExits(
            flow.assigned_account_id, flow.id.value, flow.name.value, update.updated_at, update.exited
        )
        self._ports.closing.execute(exits)


def _kept(flow: Flow, error: UniverseVolumesUnavailableError) -> UniverseRefresh:
    if not flow.configuration.assets:
        raise UniverseNotUpdatedError(str(error)) from error
    operations.warning("universo non aggiornato", extra={"flow_id": str(flow.id.value), "reason": str(error)})
    return UniverseRefresh.failed(str(error))
