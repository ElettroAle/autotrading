"""The relative strength, momentum across the assets of the flow: at every cycle the assets in a ranking by the change
of their price, long on the strongest and short on the weakest, without a model (R7.2.5, ADR
tipo-di-strategia-e-forza-relativa-deterministica).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from autotrading.domain.flows.classic_strategy import (
    ClassicStrategy,
    OpeningPlan,
    PriceChange,
    StrategyCycle,
    StrategyPreset,
    StrategySource,
    StrategyValues,
)
from autotrading.domain.flows.errors import StrategyParameterError, StrongAndWeakBeyondAssetsError
from autotrading.domain.flows.exit_plan import ExitPlan
from autotrading.domain.flows.recorded_decision import DecisionAction
from autotrading.domain.flows.risk_limits import HUNDRED
from autotrading.domain.flows.source_data import SourceData
from autotrading.domain.flows.strategy_decision import AssetDecision, RankCategory, StrategyDecision
from autotrading.domain.flows.strategy_parameter import ParameterKind, StrategyParameter, StrategyValue
from autotrading.domain.flows.trade_intent import CloseIntent, HoldIntent, OpenIntent, ReverseIntent, TradeIntent
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.italian_text import number_text, signed_text

RANKING, POSITIONS = "Classifica", "Posizioni"
RANKING_VALUE, PERIOD_HOURS, STRONG, WEAK, EXIT_BAND, MINIMUM_DATA = (
    "valore_classifica",
    "periodo_ore",
    "forti",
    "deboli",
    "fascia_uscita",
    "dato_minimo",
)
QUOTA, LEVERAGE, STOP_LOSS, TAKE_PROFIT = "quota", "leva", "stop_loss", "take_profit"
PRICE_CHANGE = "variazione"
# The source that reads the change of the price.
INDICATORS_SOURCE = "indicatori"
MINUTES_IN_AN_HOUR = 60
# A strategy gives no confidence: the risk check of a classic flow applies no minimum confidence to its openings and
# the cycle records its decisions without one (ADR tipo-di-strategia-e-forza-relativa-deterministica).
CONFIDENCE_NOT_GIVEN = 0

PARAMETERS = (
    StrategyParameter(
        RANKING_VALUE,
        "Valore di classifica",
        RANKING,
        "Il numero delle fonti attive che mette in classifica gli asset: la variazione del prezzo della fonte "
        "indicatori.",
        ParameterKind.CHOICE,
        PRICE_CHANGE,
        choices=(PRICE_CHANGE,),
    ),
    StrategyParameter(
        PERIOD_HOURS,
        "Periodo",
        RANKING,
        "Ore della variazione del prezzo su cui si fa la classifica: 336 sono 14 giorni.",
        ParameterKind.WHOLE,
        Decimal(336),
        Decimal(24),
        Decimal(2160),
    ),
    StrategyParameter(
        STRONG,
        "Forti",
        RANKING,
        "Quanti asset in cima alla classifica vanno long.",
        ParameterKind.WHOLE,
        Decimal(5),
        Decimal(0),
        Decimal(20),
    ),
    StrategyParameter(
        WEAK,
        "Deboli",
        RANKING,
        "Quanti asset in fondo alla classifica vanno short; 0 per lavorare solo long.",
        ParameterKind.WHOLE,
        Decimal(5),
        Decimal(0),
        Decimal(20),
    ),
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
    StrategyParameter(
        STOP_LOSS,
        "Stop loss",
        POSITIONS,
        "Distanza dello stop loss dal prezzo di ingresso, in percentuale; 0 per nessuno stop.",
        ParameterKind.PERCENT,
        Decimal(25),
        Decimal(0),
        Decimal(90),
    ),
    StrategyParameter(
        TAKE_PROFIT,
        "Take profit",
        POSITIONS,
        "Distanza del take profit dal prezzo di ingresso, in percentuale; vuoto per nessuno.",
        ParameterKind.PERCENT,
        None,
        Decimal(1),
        Decimal(500),
        optional=True,
    ),
)


class RelativeStrength(ClassicStrategy):
    key = "forza_relativa"
    name = "Forza relativa"
    description = "Mette in classifica gli asset per variazione di prezzo, long sui più forti e short sui più deboli."
    labels = ("più asset", "long e short", "fonte: indicatori")
    parameters = PARAMETERS
    presets = (StrategyPreset("14 giorni, 34 asset, 5 contro 5", {param.key: param.default for param in PARAMETERS}),)

    def refusal_among(self, values: StrategyValues, assets: int) -> StrategyParameterError | None:
        if assets and _whole(values, STRONG) + _whole(values, WEAK) > assets:
            return StrongAndWeakBeyondAssetsError(STRONG)
        return None

    def sources(self, values: StrategyValues) -> tuple[StrategySource, ...]:
        return (StrategySource(INDICATORS_SOURCE, _change(values)),)

    def summary(self, values: StrategyValues, assets: int, cycle_minutes: int) -> str:
        counted = f"i {assets} asset" if assets else "gli asset"
        return (
            f"{_every(cycle_minutes)} mette in classifica {counted} per variazione a {_whole(values, PERIOD_HOURS)} "
            f"ore, {_sides(_whole(values, STRONG), _whole(values, WEAK))}, {_percent(_number(values, QUOTA))} del "
            f"capitale per posizione con leva {_whole(values, LEVERAGE)}"
        )

    def opening_plan(self, values: StrategyValues) -> OpeningPlan:
        positions = _whole(values, STRONG) + _whole(values, WEAK)
        return OpeningPlan(positions, _number(values, QUOTA), _number(values, LEVERAGE))

    def stop_loss_percent(self, values: StrategyValues) -> Decimal:
        return _number(values, STOP_LOSS)

    def take_profit_percent(self, values: StrategyValues) -> Decimal | None:
        target = values.get(TAKE_PROFIT)
        return target if isinstance(target, Decimal) else None

    def decide(self, values: StrategyValues, cycle: StrategyCycle) -> StrategyDecision:
        ranking = _Ranking.of(values, cycle)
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

    values: StrategyValues
    cycle: StrategyCycle
    ranked: tuple[tuple[str, Decimal], ...]
    unranked: tuple[str, ...]

    @classmethod
    def of(cls, values: StrategyValues, cycle: StrategyCycle) -> _Ranking:
        read = _ranking_values(cycle.data, _change(values).value_name)
        with_value = {asset: read[asset] for asset in cycle.assets if asset in read}
        ranked = tuple(sorted(with_value.items(), key=lambda item: (-item[1], item[0])))
        unranked = tuple(asset for asset in cycle.assets if asset not in with_value)
        return cls(values, cycle, ranked, unranked)

    @property
    def value_label(self) -> str:
        return f"variazione {_whole(self.values, PERIOD_HOURS)}h"

    @property
    def below_minimum_data(self) -> bool:
        return Decimal(len(self.ranked)) * HUNDRED < _number(self.values, MINIMUM_DATA) * len(self.cycle.assets)

    @property
    def insufficient_note(self) -> str:
        return (
            f"dato disponibile per {len(self.ranked)} asset su {len(self.cycle.assets)}, sotto il minimo del "
            f"{_percent(_number(self.values, MINIMUM_DATA))}: mantiene"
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
        reason = f"posto {place} su {count}, {self.value_label} {_signed(value)}: {category.value}, {words}"
        return AssetDecision(asset, action, intent, reason, category, position, place, value)

    def _unranked(self, asset: str) -> AssetDecision:
        reason = f"fuori classifica: {self.value_label} non disponibile, mantiene"
        position = self.cycle.positions.get(asset)
        return AssetDecision(asset, DecisionAction.HOLD, HoldIntent(asset), reason, RankCategory.UNRANKED, position)

    def _category(self, place: int, count: int) -> RankCategory:
        strong = min(_whole(self.values, STRONG), count)
        if place <= strong:
            return RankCategory.STRONG
        if place > count - min(_whole(self.values, WEAK), count - strong):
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
        band = _whole(self.values, EXIT_BAND)
        if position is TradeSide.LONG:
            return place <= _whole(self.values, STRONG) + band
        return place > count - (_whole(self.values, WEAK) + band)

    def _opening(self, asset: str, side: TradeSide) -> OpenIntent:
        return OpenIntent(asset, side, self._margin_fraction, self._leverage, CONFIDENCE_NOT_GIVEN, ExitPlan())

    @property
    def _margin_fraction(self) -> Decimal:
        return _number(self.values, QUOTA) / HUNDRED

    @property
    def _leverage(self) -> int:
        return _whole(self.values, LEVERAGE)


def _change(values: StrategyValues) -> PriceChange:
    return PriceChange(_whole(values, PERIOD_HOURS))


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


def _number(values: StrategyValues, key: str) -> Decimal:
    value: StrategyValue = values.get(key)
    return value if isinstance(value, Decimal) else Decimal(0)


def _whole(values: StrategyValues, key: str) -> int:
    return int(_number(values, key))


def _every(cycle_minutes: int) -> str:
    if cycle_minutes % MINUTES_IN_AN_HOUR:
        return f"Ogni {cycle_minutes} minuti"
    hours = cycle_minutes // MINUTES_IN_AN_HOUR
    return "Ogni ora" if hours == 1 else f"Ogni {hours} ore"


def _sides(strong: int, weak: int) -> str:
    if strong and weak:
        return f"va long sui {strong} più forti e short sui {weak} più deboli"
    if strong:
        return f"va long sui {strong} più forti"
    if weak:
        return f"va short sui {weak} più deboli"
    return "non apre posizioni"


def _percent(value: Decimal) -> str:
    return f"{number_text(value)}%"


def _signed(value: Decimal) -> str:
    """A change with its sign and one decimal, as the reason shows it: +12,4%."""
    return f"{signed_text(value, 1)}%"
