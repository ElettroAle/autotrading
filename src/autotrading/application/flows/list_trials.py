from dataclasses import dataclass

from autotrading.application.flows.ports import TrialRepositoryPort
from autotrading.domain.flows.trial import Trial, TrialStatus
from autotrading.domain.flows.trial_results import TrialStatistics


@dataclass(frozen=True, slots=True)
class ListedTrial:
    """A trial as the list shows it: with the figures of a completed one (R4.2.4)."""

    trial: Trial
    statistics: TrialStatistics | None = None


class ListTrialsUseCase:
    def __init__(self, trials: TrialRepositoryPort) -> None:
        self._trials = trials

    def execute(self) -> tuple[ListedTrial, ...]:
        return tuple(self._listed(trial) for trial in self._trials.list())

    def _listed(self, trial: Trial) -> ListedTrial:
        if trial.status is not TrialStatus.COMPLETED:
            return ListedTrial(trial)
        return ListedTrial(trial, TrialStatistics.of(self._trials.results(trial.id)))
