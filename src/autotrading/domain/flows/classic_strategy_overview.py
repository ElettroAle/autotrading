from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from autotrading.domain.flows.classic_strategy_setup import ExposureCaps
from autotrading.domain.flows.flow_configuration import FlowConfiguration
from autotrading.domain.flows.strategy_parameter import value_text


@dataclass(frozen=True, slots=True)
class ClassicStrategyOverview:
    """The classic strategy of a configuration as it is shown: the strategy, its parameters as text, the preset it
    started from and whether its values differ from it, the sentence that sums it up and the warnings of coherence with
    the risk limits (R7.1.1, ADR tipo-di-strategia-e-forza-relativa-deterministica).
    """

    strategy: str
    name: str
    parameters: Mapping[str, str | None]
    preset: str | None
    modified: bool
    summary: str
    warnings: tuple[str, ...]

    @classmethod
    def of(cls, configuration: FlowConfiguration) -> ClassicStrategyOverview | None:
        """None for a configuration that does not decide with a classic strategy."""
        strategy = configuration.assigned_classic_strategy
        if strategy is None:
            return None
        return cls(
            strategy=strategy.strategy_key,
            name=strategy.name,
            parameters={key: value_text(value) for key, value in strategy.values.items()},
            preset=strategy.preset,
            modified=strategy.modified,
            summary=strategy.summary(len(configuration.assets), configuration.cycle_interval.minutes),
            warnings=tuple(strategy.warnings(ExposureCaps.of(configuration.risk_limits))),
        )
