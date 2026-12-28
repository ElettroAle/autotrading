from dataclasses import dataclass

from autotrading.domain.flows.flow_configuration import FlowConfiguration
from autotrading.domain.flows.strategy_kind import StrategyKind


@dataclass(frozen=True, slots=True)
class FlowDecider:
    """How a flow decides, as the lists and the ranking of the flows show it: the kind, what decides where the model
    stood (the model of a discretionary flow, the strategy of a classic one) and the preset the strategy started from
    (R7.1.1).
    """

    kind: StrategyKind
    name: str
    preset: str | None = None

    @classmethod
    def of(cls, configuration: FlowConfiguration) -> FlowDecider:
        strategy = configuration.assigned_classic_strategy
        preset = None if strategy is None else strategy.preset
        return cls(configuration.strategy_kind, configuration.decider, preset)
