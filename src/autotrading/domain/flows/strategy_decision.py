from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from autotrading.domain.flows.recorded_decision import DecisionAction, RecordedDecision
from autotrading.domain.flows.trade_intent import OpenIntent, TradeIntent
from autotrading.domain.flows.trade_side import TradeSide


class RankCategory(StrEnum):
    """Where an asset stands in the ranking of a cycle (R7.2.5)."""

    STRONG = "forte"
    WEAK = "debole"
    NEUTRAL = "neutro"
    UNRANKED = "fuori classifica"


@dataclass(frozen=True, slots=True)
class AssetDecision:
    """What a classic strategy decided on one asset, with what it read and why (R7.1.1, R7.2.5).

    The place and the value are those of the ranking, None for an asset without a value; the position is the one open
    on the asset when the cycle started.
    """

    asset: str
    action: DecisionAction
    intent: TradeIntent
    reason: str
    category: RankCategory
    position: TradeSide | None
    place: int | None = None
    value: Decimal | None = None

    @property
    def recorded(self) -> RecordedDecision:
        """The decision as the cycle records it: no confidence, the reason of the strategy as motive (R7.1.1)."""
        direction = self.intent.side if isinstance(self.intent, OpenIntent) else None
        return RecordedDecision(self.asset, self.action, direction, None, self.reason, motive=self.reason)


@dataclass(frozen=True, slots=True)
class StrategyDecision:
    """The decision of a classic strategy for a cycle: one per asset of the flow, in the order of the ranking, and the
    note of a cycle that keeps everything, such as a ranking without enough data (R7.2.5).
    """

    strategy: str
    value_label: str
    assets: tuple[AssetDecision, ...]
    note: str | None = None

    @property
    def intents(self) -> tuple[TradeIntent, ...]:
        return tuple(decision.intent for decision in self.assets)

    @property
    def recorded(self) -> tuple[RecordedDecision, ...]:
        return tuple(decision.recorded for decision in self.assets)
