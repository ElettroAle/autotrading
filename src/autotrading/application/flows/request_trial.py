from dataclasses import dataclass

from autotrading.application.flows.errors import TrialNotConfirmedError
from autotrading.application.flows.plan_trial import PlanTrialCommand, PlanTrialUseCase
from autotrading.application.flows.ports import TrialRepositoryPort
from autotrading.domain.flows.trial import Trial


@dataclass(frozen=True, slots=True)
class RequestTrialCommand:
    plan: PlanTrialCommand
    confirmed: bool = False


class RequestTrialUseCase:
    """Queues a trial the user confirmed: the worker runs it (R4.2.1, ADR coda-delle-prove-nel-worker)."""

    def __init__(self, plan: PlanTrialUseCase, trials: TrialRepositoryPort) -> None:
        self._plan = plan
        self._trials = trials

    def execute(self, command: RequestTrialCommand) -> Trial:
        if not command.confirmed:
            raise TrialNotConfirmedError
        trial = self._plan.execute(command.plan)
        self._trials.add(trial)
        return trial
