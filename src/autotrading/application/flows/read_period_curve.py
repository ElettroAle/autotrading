from dataclasses import dataclass
from datetime import datetime

from autotrading.application.flows.ports import EquitySnapshotRepositoryPort
from autotrading.application.flows.read_flow_state import ReadFlowStateCommand, ReadFlowStateUseCase
from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.flow_state import FlowState
from autotrading.domain.flows.period_curve import period_curve
from autotrading.domain.flows.statistics_period import TimeWindow


@dataclass(frozen=True, slots=True)
class ReadPeriodCurveCommand:
    """The flow, the window of its period and the instant of now the window is read at."""

    flow_id: FlowId
    window: TimeWindow
    now: datetime


class ReadPeriodCurveUseCase:
    """The values a period of a flow of the tenant is measured on: the equity its cycles recorded in the window, closed
    on its state read now when the window reaches now, and only then (ADR periodo-chiuso-sul-valore-attuale-del-flusso).
    """

    def __init__(self, equity: EquitySnapshotRepositoryPort, flow_state: ReadFlowStateUseCase) -> None:
        self._equity = equity
        self._flow_state = flow_state

    def execute(self, command: ReadPeriodCurveCommand) -> tuple[EquitySnapshot, ...]:
        recorded = self._equity.of_flow(command.flow_id.value, command.window.ending_by(command.now))

        def state_now() -> FlowState:
            return self._flow_state.execute(ReadFlowStateCommand(command.flow_id))

        return period_curve(command.window, recorded, command.now, state_now)
