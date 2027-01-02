from datetime import datetime
from uuid import UUID

from autotrading.application.flows.ports import CycleFlowReaderPort, FlowSnapshot
from autotrading.application.flows.read_cycle_flow import ReadCycleFlowCommand
from autotrading.application.flows.refresh_trial_universe import RefreshTrialUniverseUseCase
from autotrading.domain.flows.cycle_flow import CycleFlow
from autotrading.domain.flows.flow_id import FlowId


class StartTrialCycleUseCase:
    """The state a cycle of a trial starts from, after the universe of that instant (R7.2.4)."""

    def __init__(self, refresh: RefreshTrialUniverseUseCase, read_flow: CycleFlowReaderPort) -> None:
        self._refresh = refresh
        self._read_flow = read_flow

    def execute(self, flow_id: UUID, anchor: datetime, planned_at: datetime) -> FlowSnapshot[CycleFlow]:
        self._refresh.execute(planned_at)
        flow = self._read_flow.execute(ReadCycleFlowCommand(FlowId(flow_id), anchor, reconciled=False))
        return FlowSnapshot(flow.sources, flow)
