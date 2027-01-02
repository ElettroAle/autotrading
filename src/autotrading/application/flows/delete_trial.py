from uuid import UUID

from autotrading.application.flows.ports import TrialRepositoryPort
from autotrading.domain.flows.trial import TrialId


class DeleteTrialUseCase:
    def __init__(self, trials: TrialRepositoryPort) -> None:
        self._trials = trials

    def execute(self, trial_id: UUID) -> None:
        self._trials.delete(TrialId(trial_id))
