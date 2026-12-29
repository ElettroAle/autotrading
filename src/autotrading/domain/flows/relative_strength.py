"""The relative strength, momentum across the assets of the flow: at every cycle the assets in a ranking by the change
of their price, long on the strongest and short on the weakest, without a model (R7.2.5, ADR
tipo-di-strategia-e-forza-relativa-deterministica).
"""

from decimal import Decimal

from autotrading.domain.flows.classic_strategy import PriceChange, StrategyPreset, StrategyValues
from autotrading.domain.flows.errors import StrategyParameterError, StrongAndWeakBeyondAssetsError
from autotrading.domain.flows.ranking_strategy import (
    BAND_PARAMETERS,
    RANKING,
    SIZE_PARAMETERS,
    TAKE_PROFIT_PARAMETER,
    RankingStrategy,
    stop_loss_parameter,
    whole_of,
)
from autotrading.domain.flows.strategy_parameter import ParameterKind, StrategyParameter
from autotrading.domain.italian_text import signed_text

RANKING_VALUE, PERIOD_HOURS, STRONG, WEAK = "valore_classifica", "periodo_ore", "forti", "deboli"
PRICE_CHANGE = "variazione"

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
    *BAND_PARAMETERS,
    *SIZE_PARAMETERS,
    stop_loss_parameter(Decimal(25)),
    TAKE_PROFIT_PARAMETER,
)


class RelativeStrength(RankingStrategy):
    key = "forza_relativa"
    name = "Forza relativa"
    description = "Mette in classifica gli asset per variazione di prezzo, long sui più forti e short sui più deboli."
    parameters = PARAMETERS
    presets = (StrategyPreset("14 giorni, 34 asset, 5 contro 5", {param.key: param.default for param in PARAMETERS}),)
    strong_key = STRONG
    weak_key = WEAK

    def reading(self, values: StrategyValues) -> PriceChange:
        return PriceChange(whole_of(values, PERIOD_HOURS))

    def value_label(self, values: StrategyValues) -> str:
        return f"variazione {whole_of(values, PERIOD_HOURS)}h"

    def value_text(self, value: Decimal) -> str:
        """A change with its sign and one decimal, as the reason shows it: +12,4%."""
        return f"{signed_text(value, 1)}%"

    def ranking_words(self, values: StrategyValues) -> tuple[str, str]:
        ranked_by = f"variazione a {whole_of(values, PERIOD_HOURS)} ore"
        return ranked_by, _sides(whole_of(values, STRONG), whole_of(values, WEAK))

    def beyond_assets(self) -> StrategyParameterError:
        return StrongAndWeakBeyondAssetsError(STRONG)


def _sides(strong: int, weak: int) -> str:
    if strong and weak:
        return f"va long sui {strong} più forti e short sui {weak} più deboli"
    if strong:
        return f"va long sui {strong} più forti"
    if weak:
        return f"va short sui {weak} più deboli"
    return "non apre posizioni"
