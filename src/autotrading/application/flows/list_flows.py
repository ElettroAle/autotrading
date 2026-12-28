from autotrading.application.flows.ports import FlowRepositoryPort
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.strategy_kind import StrategyKind


class ListFlowsUseCase:
    """The flows in use of the tenant, or the archived ones, each with the configuration version in force (R1.1.6); only
    those of a kind of strategy when one is asked for (R7.1.1).
    """

    def __init__(self, flows: FlowRepositoryPort) -> None:
        self._flows = flows

    def execute(self, *, archived: bool = False, kind: StrategyKind | None = None) -> list[Flow]:
        listed = (
            flow
            for flow in self._flows.list()
            if (flow.status == FlowStatus.ARCHIVED) == archived
            and (kind is None or flow.configuration.strategy_kind is kind)
        )
        return sorted(listed, key=lambda flow: flow.name.value)
