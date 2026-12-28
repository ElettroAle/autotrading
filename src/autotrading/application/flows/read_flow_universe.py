from dataclasses import dataclass

from autotrading.application.flows.ports import FlowRepositoryPort, FlowUniverseRepositoryPort
from autotrading.domain.flows.asset_universe import FlowUniverse
from autotrading.domain.flows.flow_id import FlowId


@dataclass(frozen=True, slots=True)
class ReadFlowUniverseCommand:
    flow_id: FlowId


class ReadFlowUniverseUseCase:
    """The automatic universe of a flow: its parameters, the assets in force, the latest and the next update, and the
    assets that entered and left at the latest; None for a flow with the list (R7.2.4)."""

    def __init__(self, flows: FlowRepositoryPort, universes: FlowUniverseRepositoryPort) -> None:
        self._flows = flows
        self._universes = universes

    def execute(self, command: ReadFlowUniverseCommand) -> FlowUniverse | None:
        flow = self._flows.get(command.flow_id)
        parameters = flow.configuration.asset_universe
        if parameters is None:
            return None
        return FlowUniverse(parameters, self._universes.latest(flow.id))
