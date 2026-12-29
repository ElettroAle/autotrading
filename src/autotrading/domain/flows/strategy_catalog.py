from autotrading.domain.flows.classic_strategy import ClassicStrategy
from autotrading.domain.flows.errors import UnknownClassicStrategyError
from autotrading.domain.flows.low_volatility import LowVolatility
from autotrading.domain.flows.relative_strength import RelativeStrength

# The classic strategies the flows may decide with (R7.2.x).
CLASSIC_STRATEGIES: tuple[ClassicStrategy, ...] = (RelativeStrength(), LowVolatility())


def classic_strategy_of(key: str) -> ClassicStrategy:
    """The strategy of the catalog with that key; one the catalog does not have is refused."""
    strategy = next((strategy for strategy in CLASSIC_STRATEGIES if strategy.key == key), None)
    if strategy is None:
        raise UnknownClassicStrategyError(key)
    return strategy
