from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from autotrading.application.flows.ports import (
    ClosedPositionRepositoryPort,
    CycleHistoryPort,
    FlowRepositoryPort,
)
from autotrading.application.flows.read_period_curve import ReadPeriodCurveCommand, ReadPeriodCurveUseCase
from autotrading.domain.flows.capital_change import CapitalChange
from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_cost import FlowCost
from autotrading.domain.flows.flow_decider import FlowDecider
from autotrading.domain.flows.flow_ranking import FlowRanking, ranked_by_return
from autotrading.domain.flows.flow_statistics import FlowStatistics
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.statistics_period import StatisticsPeriod, StatisticsPeriodKind, TimeWindow


@dataclass(frozen=True, slots=True)
class RankFlowsCommand:
    """The period of the ranking, the same periods as the statistics (ADR 0122)."""

    period: str = StatisticsPeriodKind.ALL.value
    since: datetime | None = None
    until: datetime | None = None


# A draft has never run and an archived flow is over: neither competes with the flows at work.
_OUT_OF_RANKING = frozenset({FlowStatus.DRAFT, FlowStatus.ARCHIVED})


class RankFlowsUseCase:
    """The ranking of the flows of the tenant neither drafts nor archived with a cycle in the period, from the highest
    return compounded across the changes of the capital (R2.4.2, ADR 0135, R3.4.3).

    Return and drawdown are measured on the curve of the period, closed on the value of the flow read now when the
    period reaches now: only a flow with a cycle in the period is read (ADR
    periodo-chiuso-sul-valore-attuale-del-flusso).
    """

    def __init__(
        self,
        flows: FlowRepositoryPort,
        period_curve: ReadPeriodCurveUseCase,
        positions: ClosedPositionRepositoryPort,
        history: CycleHistoryPort,
        clock: Callable[[], datetime],
    ) -> None:
        self._flows = flows
        self._period_curve = period_curve
        self._positions = positions
        self._history = history
        self._clock = clock

    def execute(self, command: RankFlowsCommand) -> tuple[FlowRanking, ...]:
        period = StatisticsPeriod.named(command.period, command.since, command.until)
        now = self._clock()
        return ranked_by_return(self._rankings(period.window(now), now))

    def _rankings(self, window: TimeWindow, now: datetime) -> Iterator[FlowRanking]:
        for flow in self._flows.list():
            if flow.status in _OUT_OF_RANKING:
                continue
            snapshots = self._period_curve.execute(ReadPeriodCurveCommand(flow.id, window, now))
            if not snapshots:
                continue
            changes = self._flows.capital_changes_of((flow.id,)).get(flow.id, ())
            statistics = self._statistics(flow, window, snapshots, changes)
            ranking = FlowRanking.of(flow.id.value, flow.name.value, snapshots, statistics, changes)
            yield replace(ranking, decider=FlowDecider.of(flow.configuration))

    def _statistics(
        self,
        flow: Flow,
        window: TimeWindow,
        snapshots: Sequence[EquitySnapshot],
        changes: Iterable[CapitalChange],
    ) -> FlowStatistics:
        positions = self._positions.closed_within(flow.id, window)
        cost = FlowCost.of(self._history.costs_within(flow.id.value, window))
        return FlowStatistics.of(positions, cost, snapshots, changes)
