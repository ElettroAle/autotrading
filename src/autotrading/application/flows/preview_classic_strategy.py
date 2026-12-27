from collections.abc import Mapping
from dataclasses import dataclass, field

from autotrading.application.flows.ports import StrategySourcesPort
from autotrading.domain.flows.classic_strategy_setup import ClassicStrategySetup, ExposureCaps
from autotrading.domain.flows.cycle_interval import CycleInterval
from autotrading.domain.flows.errors import StrategyParameterError
from autotrading.domain.flows.selections import SourceSelection

# Without a maximum leverage yet, the leverage of the strategy has no bound to be refused against.
NO_LEVERAGE_BOUND = 1_000_000


@dataclass(frozen=True, slots=True)
class PreviewClassicStrategyCommand:
    """A classic strategy as the form has it while being filled: its parameters written as text, the preset it starts
    from, the risk limits, the number of assets and the interval of the flow (R7.1.1).
    """

    strategy: str
    parameters: Mapping[str, str | None] = field(default_factory=dict)
    preset: str | None = None
    max_leverage: int | None = None
    caps: ExposureCaps = field(default_factory=ExposureCaps)
    assets: int = 0
    cycle_minutes: int | None = None


@dataclass(frozen=True, slots=True)
class ParameterRefusal:
    parameter: str
    reason: str


@dataclass(frozen=True, slots=True)
class StrategyPreview:
    """The sentence that sums the strategy up, the refusals of its parameters, each with the parameter it concerns,
    the warnings of coherence with the risk limits and the sources the strategy activates, read-only (R7.1.1). The
    warnings never refuse; a strategy with refused parameters has neither sentence, nor warnings, nor sources.
    """

    summary: str | None
    refusals: tuple[ParameterRefusal, ...]
    warnings: tuple[str, ...]
    sources: tuple[SourceSelection, ...] = ()


class PreviewClassicStrategyUseCase:
    """What the form shows of a classic strategy before saving, computed by the rules of the flow: the dashboard
    computes no rule (R7.1.1, ADR 0116, ADR tipo-di-strategia-e-forza-relativa-deterministica).
    """

    def __init__(self, strategy_sources: StrategySourcesPort) -> None:
        self._strategy_sources = strategy_sources

    def execute(self, command: PreviewClassicStrategyCommand) -> StrategyPreview:
        setup = ClassicStrategySetup.of(command.strategy, command.parameters, command.preset)
        bound = NO_LEVERAGE_BOUND if command.max_leverage is None else command.max_leverage
        refusals = tuple(_refusal_of(error) for error in setup.refusals(command.assets, bound))
        if refusals:
            return StrategyPreview(None, refusals, ())
        minutes = CycleInterval.of(command.cycle_minutes).minutes
        sources = self._strategy_sources.execute(setup.sources)
        return StrategyPreview(setup.summary(command.assets, minutes), (), setup.warnings(command.caps), sources)


def _refusal_of(error: StrategyParameterError) -> ParameterRefusal:
    return ParameterRefusal(error.parameter, str(error))
