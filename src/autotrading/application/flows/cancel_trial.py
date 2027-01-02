from collections.abc import Callable
from datetime import datetime
from uuid import UUID

from autotrading.application.flows.ports import TrialRepositoryPort
from autotrading.domain.flows.trial import Trial, TrialId


class CancelTrialUseCase:
    """Cancels a trial queued or running: the cycles it simulated stay (R4.2.1)."""

    def __init__(self, trials: TrialRepositoryPort, clock: Callable[[], datetime]) -> None:
        self._trials = trials
        self._clock = clock

    def execute(self, trial_id: UUID) -> Trial:
        return self._trials.cancel(TrialId(trial_id), self._clock())
