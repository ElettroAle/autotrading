from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from autotrading.application.flows.ports import (
    ClosedPositionRepositoryPort,
    CycleHistoryPort,
    FlowRepositoryPort,
)
from autotrading.application.flows.read_period_curve import ReadPeriodCurveCommand, ReadPeriodCurveUseCase
from autotrading.domain.flows.flow_cost import FlowCost
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.flow_statistics import FlowStatistics
from autotrading.domain.flows.statistics_period import StatisticsPeriod, StatisticsPeriodKind


@dataclass(frozen=True, slots=True)
class ReadFlowStatisticsCommand:
    flow_id: UUID
    period: str = StatisticsPeriodKind.ALL.value
    since: datetime | None = None
    until: datetime | None = None


class ReadFlowStatisticsUseCase:
    """The statistics of a flow of the tenant over a period, from its closed positions, its model calls and the values
    of its period with the changes of its capital (R2.2.6, ADR rendimento-del-periodo-nelle-statistiche): the values its
    cycles recorded, closed on its value now when the period reaches now (ADR
    periodo-chiuso-sul-valore-attuale-del-flusso).
    """

    def __init__(
        self,
        flows: FlowRepositoryPort,
        positions: ClosedPositionRepositoryPort,
        history: CycleHistoryPort,
        period_curve: ReadPeriodCurveUseCase,
        clock: Callable[[], datetime],
    ) -> None:
        self._flows = flows
        self._positions = positions
        self._history = history
        self._period_curve = period_curve
        self._clock = clock

    def execute(self, command: ReadFlowStatisticsCommand) -> FlowStatistics:
        period = StatisticsPeriod.named(command.period, command.since, command.until)
        flow = self._flows.get(FlowId(command.flow_id))
        now = self._clock()
        window = period.window(now)
        positions = self._positions.closed_within(flow.id, window)
        cost = FlowCost.of(self._history.costs_within(flow.id.value, window))
        values = self._period_curve.execute(ReadPeriodCurveCommand(flow.id, window, now))
        changes = self._flows.capital_changes_of((flow.id,)).get(flow.id, ())
        return FlowStatistics.of(positions, cost, values, changes)
