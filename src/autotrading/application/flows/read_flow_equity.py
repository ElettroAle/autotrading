from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from autotrading.application.flows.ports import (
    EquityReadingRepositoryPort,
    EquitySnapshotRepositoryPort,
    FlowRepositoryPort,
)
from autotrading.domain.flows.equity_snapshot import FlowEquity
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.statistics_period import StatisticsPeriod, StatisticsPeriodKind


@dataclass(frozen=True, slots=True)
class ReadFlowEquityCommand:
    """The flow and the period of its curve, the same periods as the statistics (ADR 0122), and whether the values read
    between the cycles come with it (R2.2.8).
    """

    flow_id: UUID
    period: str = StatisticsPeriodKind.ALL.value
    since: datetime | None = None
    until: datetime | None = None
    detailed: bool = False


class ReadFlowEquityUseCase:
    """The equity curve of a flow of the tenant in the period the user chooses: a point for each cycle (R2.2.3) and,
    in detail, the values read between them (R2.2.8, ADR curva-dell-equity-dettagliata-con-i-cicli-marcati).
    """

    def __init__(
        self,
        flows: FlowRepositoryPort,
        equity: EquitySnapshotRepositoryPort,
        readings: EquityReadingRepositoryPort,
        clock: Callable[[], datetime],
    ) -> None:
        self._flows = flows
        self._equity = equity
        self._readings = readings
        self._clock = clock

    def execute(self, command: ReadFlowEquityCommand) -> FlowEquity:
        period = StatisticsPeriod.named(command.period, command.since, command.until)
        flow = self._flows.get(FlowId(command.flow_id))
        now = self._clock()
        window = period.window(now)
        snapshots = self._equity.of_flow(flow.id.value, window.ending_by(now))
        readings = self._readings.of_flow(flow.id.value, window.ending_by(now)) if command.detailed else []
        return FlowEquity(flow.configuration.allocated_capital, tuple(snapshots), tuple(readings))
