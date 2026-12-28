from collections.abc import Sequence

from autotrading.domain.flows.classic_strategy import StrategySource
from autotrading.domain.flows.selections import DEFAULT_WEIGHT, AdapterSelection, SourceSelection

MARKET_ADAPTER = "Hyperliquid"


class FakeStrategySourcesAdapter:
    """The sources a classic strategy activates, each read by the market adapter with its default parameters, keeping
    the sources asked for.
    """

    def __init__(self) -> None:
        self.asked: list[tuple[StrategySource, ...]] = []

    def execute(self, sources: Sequence[StrategySource]) -> tuple[SourceSelection, ...]:
        self.asked.append(tuple(sources))
        return tuple(
            SourceSelection(source.name, (AdapterSelection(MARKET_ADAPTER, DEFAULT_WEIGHT, {}),)) for source in sources
        )
