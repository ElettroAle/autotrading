"""The strategies that put the assets of the flow in a ranking by one value and go long on those at the top and short
on those at the bottom, without a model: what the relative strength and the low volatility share (R7.2.5, R7.2.7, ADR
tipo-di-strategia-e-forza-relativa-deterministica).
"""

from abc import abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import ClassVar

from autotrading.domain.flows.classic_strategy import (
    ClassicStrategy,
    OpeningPlan,
    StrategyCycle,
    StrategyReading,
    StrategySource,
    StrategyValues,
)
from autotrading.domain.flows.errors import StrategyParameterError
from autotrading.domain.flows.exit_plan import ExitPlan
from autotrading.domain.flows.recorded_decision import DecisionAction
from autotrading.domain.flows.risk_limits import HUNDRED
from autotrading.domain.flows.source_data import SourceData
from autotrading.domain.flows.strategy_decision import AssetDecision, RankCategory, StrategyDecision
from autotrading.domain.flows.strategy_parameter import ParameterKind, StrategyParameter, StrategyValue
from autotrading.domain.flows.trade_intent import CloseIntent, HoldIntent, OpenIntent, ReverseIntent, TradeIntent
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.italian_text import number_text

RANKING, POSITIONS = "Classifica", "Posizioni"
EXIT_BAND, MINIMUM_DATA = "fascia_uscita", "dato_minimo"
QUOTA, LEVERAGE, STOP_LOSS, TAKE_PROFIT = "quota", "leva", "stop_loss", "take_profit"
# The source that reads the values the assets are ranked by.
INDICATORS_SOURCE = "indicatori"
MINUTES_IN_AN_HOUR = 60
# A strategy gives no confidence: the risk check of a classic flow applies no minimum confidence to its openings and
# the cycle records its decisions without one (ADR tipo-di-strategia-e-forza-relativa-deterministica).
CONFIDENCE_NOT_GIVEN = 0


def stop_loss_parameter(default: Decimal) -> StrategyParameter:
    return StrategyParameter(
        STOP_LOSS,
        "Stop loss",
        POSITIONS,
        "Distanza dello stop loss dal prezzo di ingresso, in percentuale; 0 per nessuno stop.",
        ParameterKind.PERCENT,
        default,
        Decimal(0),
        Decimal(90),
    )


# The parameters every ranking strategy has after those of its own ranking.
BAND_PARAMETERS = (
    StrategyParameter(
        EXIT_BAND,
        "Fascia di uscita",
        RANKING,
        "Posti in più prima di chiudere: un long resta finché l'asset è fra i primi forti più la fascia, uno short "
        "finché è fra gli ultimi deboli più la fascia.",
        ParameterKind.WHOLE,
        Decimal(0),
        Decimal(0),
        Decimal(20),
    ),
    StrategyParameter(
        MINIMUM_DATA,
        "Dato minimo",
        RANKING,
        "Quota degli asset che deve avere il valore di classifica: sotto, il ciclo mantiene tutto.",
        ParameterKind.PERCENT,
        Decimal(50),
        Decimal(10),
        Decimal(100),
    ),
)
SIZE_PARAMETERS = (
    StrategyParameter(
        QUOTA,
        "Quota per posizione",
        POSITIONS,
        "Margine di ogni posizione, in percentuale del capitale del flusso.",
        ParameterKind.PERCENT,
        Decimal(6),
        Decimal("0.5"),
        Decimal(50),
    ),
    StrategyParameter(
        LEVERAGE,
        "Leva",
        POSITIONS,
        "Leva di ogni posizione, fino alla leva massima del flusso.",
        ParameterKind.WHOLE,
        Decimal(2),
        Decimal(1),
    ),
)
TAKE_PROFIT_PARAMETER = StrategyParameter(
    TAKE_PROFIT,
    "Take profit",
    POSITIONS,
    "Distanza del take profit dal prezzo di ingresso, in percentuale; vuoto per nessuno.",
    ParameterKind.PERCENT,
    None,
    Decimal(1),
    Decimal(500),
    optional=True,
)


class RankingStrategy(ClassicStrategy):
    """A strategy of the catalog that ranks the assets by one value of the indicators."""

    labels = ("più asset", "long e short", "fonte: indicatori")
    # The parameters that count the assets at the top and at the bottom of the ranking.
    strong_key: str
    weak_key: str
    # Whether the top of the ranking, where the strategy goes long, has the lowest values.
    lowest_first: bool = False
    # The words of the reasons for the categories, where the strategy has its own.
    category_words: ClassVar[Mapping[RankCategory, str]] = {}

    @abstractmethod
    def reading(self, values: StrategyValues) -> StrategyReading:
        """What the indicators read for every asset to rank it."""

    @abstractmethod
    def value_label(self, values: StrategyValues) -> str: ...

    @abstractmethod
    def value_text(self, value: Decimal) -> str: ...

    @abstractmethod
    def ranking_words(self, values: StrategyValues) -> tuple[str, str]:
        """The sentence of the summary: what the assets are ranked by and what the strategy does at the two ends."""

    @abstractmethod
    def beyond_assets(self) -> StrategyParameterError:
        """The refusal of more assets at the two ends than the flow has."""

    def refusal_among(self, values: StrategyValues, assets: int) -> StrategyParameterError | None:
        if assets and whole_of(values, self.strong_key) + whole_of(values, self.weak_key) > assets:
            return self.beyond_assets()
        return None

    def sources(self, values: StrategyValues) -> tuple[StrategySource, ...]:
        return (StrategySource(INDICATORS_SOURCE, self.reading(values)),)

    def summary(self, values: StrategyValues, assets: int, cycle_minutes: int) -> str:
        counted = f"i {assets} asset" if assets else "gli asset"
        ranked_by, sides = self.ranking_words(values)
        return (
            f"{_every(cycle_minutes)} mette in classifica {counted} per {ranked_by}, {sides}, "
            f"{_percent(number_of(values, QUOTA))} del capitale per posizione con leva {whole_of(values, LEVERAGE)}"
        )

    def opening_plan(self, values: StrategyValues) -> OpeningPlan:
        positions = whole_of(values, self.strong_key) + whole_of(values, self.weak_key)
        return OpeningPlan(positions, number_of(values, QUOTA), number_of(values, LEVERAGE))

    def stop_loss_percent(self, values: StrategyValues) -> Decimal:
        return number_of(values, STOP_LOSS)

    def take_profit_percent(self, values: StrategyValues) -> Decimal | None:
        target = values.get(TAKE_PROFIT)
        return target if isinstance(target, Decimal) else None

    def decide(self, values: StrategyValues, cycle: StrategyCycle) -> StrategyDecision:
        ranking = _Ranking.of(self, values, cycle)
        label = ranking.value_label
        if ranking.below_minimum_data:
            note = ranking.insufficient_note
            return StrategyDecision(self.name, label, ranking.kept_with(note), note)
        return StrategyDecision(self.name, label, ranking.decisions())


@dataclass(frozen=True, slots=True)
class _Ranking:
    """The assets of a cycle in the ranking: those with a value from the highest down, the same value in alphabetical
    order, then those without one, out of the ranking.
    """

    strategy: RankingStrategy
    values: StrategyValues
    cycle: StrategyCycle
    ranked: tuple[tuple[str, Decimal], ...]
    unranked: tuple[str, ...]

    @classmethod
    def of(cls, strategy: RankingStrategy, values: StrategyValues, cycle: StrategyCycle) -> _Ranking:
        read = _ranking_values(cycle.data, strategy.reading(values).value_name)
        with_value = {asset: read[asset] for asset in cycle.assets if asset in read}
        sign = 1 if strategy.lowest_first else -1
        ranked = tuple(sorted(with_value.items(), key=lambda item: (sign * item[1], item[0])))
        unranked = tuple(asset for asset in cycle.assets if asset not in with_value)
        return cls(strategy, values, cycle, ranked, unranked)

    @property
    def value_label(self) -> str:
        return self.strategy.value_label(self.values)

    @property
    def below_minimum_data(self) -> bool:
        return Decimal(len(self.ranked)) * HUNDRED < number_of(self.values, MINIMUM_DATA) * len(self.cycle.assets)

    @property
    def insufficient_note(self) -> str:
        return (
            f"dato disponibile per {len(self.ranked)} asset su {len(self.cycle.assets)}, sotto il minimo del "
            f"{_percent(number_of(self.values, MINIMUM_DATA))}: mantiene"
        )

    def kept_with(self, note: str) -> tuple[AssetDecision, ...]:
        """Every asset kept as it is, with the note of the cycle as its reason."""
        values = dict(self.ranked)
        return tuple(
            AssetDecision(
                asset,
                DecisionAction.HOLD,
                HoldIntent(asset),
                note,
                RankCategory.UNRANKED,
                self.cycle.positions.get(asset),
                value=values.get(asset),
            )
            for asset in self.cycle.assets
        )

    def decisions(self) -> tuple[AssetDecision, ...]:
        count = len(self.ranked)
        ranked = tuple(self._ranked(place, asset, value, count) for place, (asset, value) in enumerate(self.ranked, 1))
        return (*ranked, *(self._unranked(asset) for asset in self.unranked))

    def _ranked(self, place: int, asset: str, value: Decimal, count: int) -> AssetDecision:
        category = self._category(place, count)
        position = self.cycle.positions.get(asset)
        action, intent, words = self._choice(asset, category, position, place, count)
        named = self.strategy.category_words.get(category, category.value)
        reason = f"posto {place} su {count}, {self.value_label} {self.strategy.value_text(value)}: {named}, {words}"
        return AssetDecision(asset, action, intent, reason, category, position, place, value)

    def _unranked(self, asset: str) -> AssetDecision:
        reason = f"fuori classifica: {self.value_label} non disponibile, mantiene"
        position = self.cycle.positions.get(asset)
        return AssetDecision(asset, DecisionAction.HOLD, HoldIntent(asset), reason, RankCategory.UNRANKED, position)

    def _category(self, place: int, count: int) -> RankCategory:
        strong = min(whole_of(self.values, self.strategy.strong_key), count)
        if place <= strong:
            return RankCategory.STRONG
        if place > count - min(whole_of(self.values, self.strategy.weak_key), count - strong):
            return RankCategory.WEAK
        return RankCategory.NEUTRAL

    def _choice(
        self, asset: str, category: RankCategory, position: TradeSide | None, place: int, count: int
    ) -> tuple[DecisionAction, TradeIntent, str]:
        if category is RankCategory.STRONG:
            return self._towards(asset, TradeSide.LONG, position)
        if category is RankCategory.WEAK:
            return self._towards(asset, TradeSide.SHORT, position)
        if position is None:
            return DecisionAction.HOLD, HoldIntent(asset), "senza posizione, mantiene"
        if self._within_exit_band(position, place, count):
            return DecisionAction.HOLD, HoldIntent(asset), f"già {position.value}, nella fascia di uscita, mantiene"
        return DecisionAction.CLOSE, CloseIntent(asset), f"in {position.value}, chiude"

    def _towards(
        self, asset: str, side: TradeSide, position: TradeSide | None
    ) -> tuple[DecisionAction, TradeIntent, str]:
        if position is None:
            return DecisionAction.OPEN, self._opening(asset, side), f"senza posizione, apre {side.value}"
        if position is side:
            return DecisionAction.HOLD, HoldIntent(asset), f"già {side.value}, mantiene"
        reversal = ReverseIntent(asset, self._margin_fraction, self._leverage, CONFIDENCE_NOT_GIVEN, ExitPlan())
        return DecisionAction.REVERSE, reversal, f"in {position.value}, inverte"

    def _within_exit_band(self, position: TradeSide, place: int, count: int) -> bool:
        band = whole_of(self.values, EXIT_BAND)
        if position is TradeSide.LONG:
            return place <= whole_of(self.values, self.strategy.strong_key) + band
        return place > count - (whole_of(self.values, self.strategy.weak_key) + band)

    def _opening(self, asset: str, side: TradeSide) -> OpenIntent:
        return OpenIntent(asset, side, self._margin_fraction, self._leverage, CONFIDENCE_NOT_GIVEN, ExitPlan())

    @property
    def _margin_fraction(self) -> Decimal:
        return number_of(self.values, QUOTA) / HUNDRED

    @property
    def _leverage(self) -> int:
        return whole_of(self.values, LEVERAGE)


def _ranking_values(data: Sequence[SourceData], key: str) -> dict[str, Decimal]:
    """The value of every asset the indicators read; a value missing or not a number is no value."""
    values: dict[str, Decimal] = {}
    for entry in data:
        if entry.source != INDICATORS_SOURCE or entry.asset is None:
            continue
        value = _decimal(entry.values, key)
        if value is not None:
            values[entry.asset] = value
    return values


def _decimal(values: Mapping[str, str], key: str) -> Decimal | None:
    text = values.get(key)
    if text is None:
        return None
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None
    return value if value.is_finite() else None


def number_of(values: StrategyValues, key: str) -> Decimal:
    value: StrategyValue = values.get(key)
    return value if isinstance(value, Decimal) else Decimal(0)


def whole_of(values: StrategyValues, key: str) -> int:
    return int(number_of(values, key))


def _every(cycle_minutes: int) -> str:
    if cycle_minutes % MINUTES_IN_AN_HOUR:
        return f"Ogni {cycle_minutes} minuti"
    hours = cycle_minutes // MINUTES_IN_AN_HOUR
    return "Ogni ora" if hours == 1 else f"Ogni {hours} ore"


def _percent(value: Decimal) -> str:
    return f"{number_text(value)}%"
