from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from autotrading.application.flows.ports import (
    ClosedPositionRepositoryPort,
    CycleHistoryPort,
    FlowRepositoryPort,
    TrialRepositoryPort,
)
from autotrading.application.flows.read_period_curve import ReadPeriodCurveCommand, ReadPeriodCurveUseCase
from autotrading.domain.flows.capital_change import CapitalChange
from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_cost import FlowCost
from autotrading.domain.flows.flow_decider import FlowDecider
from autotrading.domain.flows.flow_ranking import FlowRanking, RankedTrial, ranked_by_return
from autotrading.domain.flows.flow_statistics import FlowStatistics
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.statistics_period import StatisticsPeriod, StatisticsPeriodKind, TimeWindow
from autotrading.domain.flows.trial import Trial, TrialStatus


@dataclass(frozen=True, slots=True)
class RankFlowsCommand:
    """The period of the ranking, the same periods as the statistics (ADR 0122)."""

    period: str = StatisticsPeriodKind.ALL.value
    since: datetime | None = None
    until: datetime | None = None
    # The completed trials beside the flows, only when asked (R4.2.4, ADR le-prove-in-classifica-su-richiesta).
    include_trials: bool = False


# A draft has never run and an archived flow is over: neither competes with the flows at work.
_OUT_OF_RANKING = frozenset({FlowStatus.DRAFT, FlowStatus.ARCHIVED})


@dataclass(frozen=True, slots=True)
class RankingRecords:
    """What the figures of a row are read from: the closed positions and the costs of the cycles of the flows, and the
    trials with what they left (R2.4.2, R4.2.4).
    """

    positions: ClosedPositionRepositoryPort
    history: CycleHistoryPort
    trials: TrialRepositoryPort


class RankFlowsUseCase:
    """The ranking of the flows of the tenant neither drafts nor archived with a cycle in the period, from the highest
    return compounded across the changes of the capital (R2.4.2, ADR 0135, R3.4.3).

    Return and drawdown are measured on the curve of the period, closed on the value of the flow read now when the
    period reaches now: only a flow with a cycle in the period is read (ADR
    periodo-chiuso-sul-valore-attuale-del-flusso).

    With the trials, every completed one is ranked with the same figures on the part of its own curve within the
    period, and one without points in it is left out (R4.2.4).
    """

    def __init__(
        self,
        flows: FlowRepositoryPort,
        period_curve: ReadPeriodCurveUseCase,
        records: RankingRecords,
        clock: Callable[[], datetime],
    ) -> None:
        self._flows = flows
        self._period_curve = period_curve
        self._records = records
        self._clock = clock

    def execute(self, command: RankFlowsCommand) -> tuple[FlowRanking, ...]:
        period = StatisticsPeriod.named(command.period, command.since, command.until)
        now = self._clock()
        window = period.window(now)
        trials = self._trial_rankings(window) if command.include_trials else ()
        return ranked_by_return((*self._rankings(window, now), *trials))

    def _trial_rankings(self, window: TimeWindow) -> Iterator[FlowRanking]:
        for trial in self._records.trials.list():
            if trial.status is not TrialStatus.COMPLETED:
                continue
            ranking = self._trial_ranking(trial, window)
            if ranking is not None:
                yield ranking

    def _trial_ranking(self, trial: Trial, window: TimeWindow) -> FlowRanking | None:
        results = self._records.trials.results(trial.id)
        snapshots = [point.snapshot for point in results.equity if window.contains(point.snapshot.planned_at)]
        if not snapshots:
            return None
        positions = [position for position in results.positions if window.contains(position.closing.at)]
        statistics = FlowStatistics.of(positions, FlowCost.of(()), snapshots)
        ranking = FlowRanking.of(trial.subject.flow_id.value, trial.subject.flow_name, snapshots, statistics)
        return replace(ranking, trial=RankedTrial(trial.id.value, trial.period.since, trial.period.until))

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
        positions = self._records.positions.closed_within(flow.id, window)
        cost = FlowCost.of(self._records.history.costs_within(flow.id.value, window))
        return FlowStatistics.of(positions, cost, snapshots, changes)
