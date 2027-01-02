from autotrading.application.flows.ports import TrialRepositoryPort
from autotrading.domain.flows.trial import Trial


class ListTrialsUseCase:
    def __init__(self, trials: TrialRepositoryPort) -> None:
        self._trials = trials

    def execute(self) -> tuple[Trial, ...]:
        return self._trials.list()
