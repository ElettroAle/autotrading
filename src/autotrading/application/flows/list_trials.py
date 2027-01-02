from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

from autotrading.application.flows.ports import ModelCutoffRepositoryPort, TrialRepositoryPort
from autotrading.domain.flows.model_cutoff import NO_NOTICE, CutoffNotice
from autotrading.domain.flows.trial import Trial, TrialStatus
from autotrading.domain.flows.trial_results import TrialStatistics


@dataclass(frozen=True, slots=True)
class ListedTrial:
    """A trial as the list shows it: with the figures of a completed one (R4.2.4) and the warning on the cutoff of its
    model (R4.2.5).
    """

    trial: Trial
    statistics: TrialStatistics | None = None
    notice: CutoffNotice = NO_NOTICE


class ListTrialsUseCase:
    def __init__(self, trials: TrialRepositoryPort, cutoffs: ModelCutoffRepositoryPort) -> None:
        self._trials = trials
        self._cutoffs = cutoffs

    def execute(self) -> tuple[ListedTrial, ...]:
        declared = self._cutoffs.declared()
        return tuple(self._listed(trial, declared) for trial in self._trials.list())

    def _listed(self, trial: Trial, declared: Mapping[str, date]) -> ListedTrial:
        notice = trial.cutoff_notice(declared)
        if trial.status is not TrialStatus.COMPLETED:
            return ListedTrial(trial, notice=notice)
        return ListedTrial(trial, TrialStatistics.of(self._trials.results(trial.id)), notice)
