from dataclasses import dataclass
from decimal import Decimal

from autotrading.application.flows.plan_trial import PlanTrialCommand, PlanTrialUseCase
from autotrading.domain.flows.trial import Trial


@dataclass(frozen=True, slots=True)
class TrialEstimate:
    """What a trial would do before it is confirmed (R4.2.1): a classic strategy calls no model, so it costs none."""

    trial: Trial
    model_cost_usd: Decimal = Decimal(0)


class EstimateTrialUseCase:
    def __init__(self, plan: PlanTrialUseCase) -> None:
        self._plan = plan

    def execute(self, command: PlanTrialCommand) -> TrialEstimate:
        return TrialEstimate(self._plan.execute(command))
