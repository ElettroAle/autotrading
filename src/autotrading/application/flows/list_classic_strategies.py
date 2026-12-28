from autotrading.domain.flows.classic_strategy import ClassicStrategy
from autotrading.domain.flows.strategy_catalog import CLASSIC_STRATEGIES


class ListClassicStrategiesUseCase:
    """The catalog of the classic strategies: name, what each does, labels, parameters in groups with defaults, values
    admitted and info, and presets (R7.1.1, ADR tipo-di-strategia-e-forza-relativa-deterministica).
    """

    def execute(self) -> tuple[ClassicStrategy, ...]:
        return CLASSIC_STRATEGIES
