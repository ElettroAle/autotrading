from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from autotrading.application.flows.plan_trial import PlanTrialCommand, PlanTrialUseCase
from autotrading.application.flows.ports import (
    CycleHistoryPort,
    FlowRepositoryPort,
    ModelCutoffRepositoryPort,
    ModelDescriptionsPort,
)
from autotrading.domain.flows.flow_cost import CycleCost
from autotrading.domain.flows.model_cutoff import NO_NOTICE, CutoffNotice, ModelCutoff
from autotrading.domain.flows.trial import Trial
from autotrading.domain.flows.trial_cost import TYPICAL_INPUT_TOKENS, TYPICAL_OUTPUT_TOKENS, TrialCostEstimate


@dataclass(frozen=True, slots=True)
class TrialEstimate:
    """What a trial would do before it is confirmed (R4.2.1): the calls to the model and their expected cost, none for
    a classic strategy, and what is known of the cutoff of the model (R4.2.5).
    """

    trial: Trial
    cost: TrialCostEstimate
    cutoff: ModelCutoff | None = None
    notice: CutoffNotice = NO_NOTICE

    @property
    def cutoff_day(self) -> date | None:
        return None if self.cutoff is None else self.cutoff.day

    @property
    def cutoff_origin(self) -> str | None:
        return None if self.cutoff is None else self.cutoff.origin.value


@dataclass(frozen=True, slots=True)
class TrialEstimateSources:
    """What an estimate is read from: the flow, its past calls, the catalog and the cutoffs the user declared."""

    flows: FlowRepositoryPort
    history: CycleHistoryPort
    models: ModelDescriptionsPort
    cutoffs: ModelCutoffRepositoryPort


class EstimateTrialUseCase:
    def __init__(self, plan: PlanTrialUseCase, sources: TrialEstimateSources) -> None:
        self._plan = plan
        self._sources = sources

    def execute(self, command: PlanTrialCommand) -> TrialEstimate:
        trial = self._plan.execute(command)
        declared = self._sources.cutoffs.declared()
        return TrialEstimate(trial, self._cost(trial), trial.cutoff(declared), trial.cutoff_notice(declared))

    def _cost(self, trial: Trial) -> TrialCostEstimate:
        if trial.model is None:
            return TrialCostEstimate.without_model()
        return TrialCostEstimate.of(trial.cycles_total, self._latest_costs(trial), self._typical_cost(trial.model))

    def _latest_costs(self, trial: Trial) -> list[Decimal]:
        """The costs of the calls of the flow, oldest first; none when the trial asks another model."""
        saved = self._sources.flows.get(trial.subject.flow_id).configuration.model
        if saved is None or saved.name != trial.model:
            return []
        costs = sorted(self._sources.history.costs(trial.subject.flow_id.value), key=_planned_at)
        return [each.cost.cost_usd for each in costs if each.cost is not None and each.cost.cost_usd is not None]

    def _typical_cost(self, model: str) -> Decimal | None:
        prices = self._sources.models.execute(model).prices
        if prices is None:
            return None
        return prices.cost_of(TYPICAL_INPUT_TOKENS, TYPICAL_OUTPUT_TOKENS)


def _planned_at(cost: CycleCost) -> float:
    return cost.planned_at.timestamp()
