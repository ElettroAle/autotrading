from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime
from uuid import UUID

from autotrading.application.flows.ports import ModelCutoffRepositoryPort, TrialRepositoryPort
from autotrading.domain.flows.equity_snapshot import FlowEquity
from autotrading.domain.flows.model_cutoff import NO_NOTICE, CutoffNotice
from autotrading.domain.flows.statistics_period import StatisticsPeriod, StatisticsPeriodKind
from autotrading.domain.flows.trial import Trial, TrialId
from autotrading.domain.flows.trial_results import TrialResults, TrialStatistics


@dataclass(frozen=True, slots=True)
class ReadTrialCommand:
    """The trial and the period of its curve, the same periods as the curve of a flow (ADR 0122)."""

    trial_id: UUID
    period: str = StatisticsPeriodKind.ALL.value
    since: datetime | None = None
    until: datetime | None = None


@dataclass(frozen=True, slots=True)
class TrialView:
    trial: Trial
    results: TrialResults
    statistics: TrialStatistics | None
    notice: CutoffNotice = NO_NOTICE
    # The curve shown, which the change of each point is measured on as for a flow (R2.4.3); built once for all the
    # points (ADR punti-dell-equity-curve-calcolati-una-volta-per-lettura).
    curve: FlowEquity = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        snapshots = tuple(point.snapshot for point in self.results.equity)
        object.__setattr__(self, "curve", FlowEquity(self.trial.terms.capital, snapshots))


class ReadTrialUseCase:
    """A trial with its equity over the period, the positions it closed and the figures of the whole trial (R4.2.1,
    R4.2.4).
    """

    def __init__(
        self, trials: TrialRepositoryPort, cutoffs: ModelCutoffRepositoryPort, clock: Callable[[], datetime]
    ) -> None:
        self._trials = trials
        self._cutoffs = cutoffs
        self._clock = clock

    def execute(self, command: ReadTrialCommand) -> TrialView:
        period = StatisticsPeriod.named(command.period, command.since, command.until)
        trial = self._trials.get(TrialId(command.trial_id))
        results = self._trials.results(trial.id)
        window = period.window(self._clock())
        # The period applies to the curve alone: the positions are those of the whole trial.
        shown = replace(results, equity=results.within(window).equity)
        notice = trial.cutoff_notice(self._cutoffs.declared())
        return TrialView(trial, shown, TrialStatistics.of(results), notice)
