from datetime import datetime
from uuid import UUID

from autotrading.application.flows.ports import CycleFlowReaderPort
from autotrading.application.flows.read_cycle_flow import ReadCycleFlowCommand
from autotrading.domain.flows.cycle_flow import CycleFlow
from autotrading.domain.flows.flow_id import FlowId


class EndTrialCycleUseCase:
    """The state of the trial at the end of a cycle: the exchange already holds what its orders did."""

    def __init__(self, read_flow: CycleFlowReaderPort) -> None:
        self._read_flow = read_flow

    def execute(
        self,
        flow_id: UUID,
        anchor: datetime,
        executions: object,  # noqa: ARG002 - the signature of the port: the exchange holds them
    ) -> CycleFlow:
        return self._read_flow.execute(ReadCycleFlowCommand(FlowId(flow_id), anchor, reconciled=False))
