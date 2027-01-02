from dataclasses import dataclass
from uuid import UUID

from autotrading.application.flows.ports import TrialRepositoryPort
from autotrading.domain.flows.trial import Trial, TrialId
from autotrading.domain.flows.trial_results import TrialResults, TrialStatistics


@dataclass(frozen=True, slots=True)
class TrialView:
    trial: Trial
    results: TrialResults
    statistics: TrialStatistics | None


class ReadTrialUseCase:
    """A trial with its equity over time, the positions it closed and its figures (R4.2.1)."""

    def __init__(self, trials: TrialRepositoryPort) -> None:
        self._trials = trials

    def execute(self, trial_id: UUID) -> TrialView:
        trial = self._trials.get(TrialId(trial_id))
        results = self._trials.results(trial.id)
        return TrialView(trial, results, TrialStatistics.of(results))
