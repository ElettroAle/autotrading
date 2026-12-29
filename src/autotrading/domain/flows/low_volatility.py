"""The low volatility: at every cycle the assets of the flow in a ranking by the volatility of their last days, long on
the calmest and short on the most agitated, without a model (R7.2.7, ADR strategia-classica-bassa-volatilita).
"""

from collections.abc import Mapping
from decimal import Decimal
from typing import ClassVar

from autotrading.domain.flows.classic_strategy import DailyVolatility, StrategyPreset, StrategyValues
from autotrading.domain.flows.errors import CalmAndAgitatedBeyondAssetsError, StrategyParameterError
from autotrading.domain.flows.ranking_strategy import (
    BAND_PARAMETERS,
    RANKING,
    SIZE_PARAMETERS,
    TAKE_PROFIT_PARAMETER,
    RankingStrategy,
    stop_loss_parameter,
    whole_of,
)
from autotrading.domain.flows.strategy_decision import RankCategory
from autotrading.domain.flows.strategy_parameter import ParameterKind, StrategyParameter
from autotrading.domain.italian_text import number_text

VOLATILITY_PERIOD, CALM, AGITATED = "giorni_volatilita", "calmi", "agitati"

PARAMETERS = (
    StrategyParameter(
        VOLATILITY_PERIOD,
        "Giorni di volatilità",
        RANKING,
        "Giorni chiusi su cui si misura la volatilità delle variazioni giornaliere del prezzo.",
        ParameterKind.WHOLE,
        Decimal(30),
        Decimal(2),
        Decimal(365),
    ),
    StrategyParameter(
        CALM,
        "Calmi",
        RANKING,
        "Quanti asset con la volatilità più bassa vanno long.",
        ParameterKind.WHOLE,
        Decimal(5),
        Decimal(0),
        Decimal(20),
    ),
    StrategyParameter(
        AGITATED,
        "Agitati",
        RANKING,
        "Quanti asset con la volatilità più alta vanno short; 0 per lavorare solo long.",
        ParameterKind.WHOLE,
        Decimal(5),
        Decimal(0),
        Decimal(20),
    ),
    *BAND_PARAMETERS,
    *SIZE_PARAMETERS,
    stop_loss_parameter(Decimal(35)),
    TAKE_PROFIT_PARAMETER,
)


class LowVolatility(RankingStrategy):
    key = "bassa_volatilita"
    name = "Bassa volatilità"
    description = "Mette in classifica gli asset per volatilità, long sui più calmi e short sui più agitati."
    parameters = PARAMETERS
    presets = (StrategyPreset("30 giorni, 5 contro 5", {param.key: param.default for param in PARAMETERS}),)
    strong_key = CALM
    weak_key = AGITATED
    lowest_first = True
    category_words: ClassVar[Mapping[RankCategory, str]] = {RankCategory.STRONG: "calmo", RankCategory.WEAK: "agitato"}

    def reading(self, values: StrategyValues) -> DailyVolatility:
        return DailyVolatility(whole_of(values, VOLATILITY_PERIOD))

    def value_label(self, values: StrategyValues) -> str:
        return f"volatilità {whole_of(values, VOLATILITY_PERIOD)}g"

    def value_text(self, value: Decimal) -> str:
        return f"{number_text(value.quantize(Decimal('0.1')))}%"

    def ranking_words(self, values: StrategyValues) -> tuple[str, str]:
        calm, agitated = whole_of(values, CALM), whole_of(values, AGITATED)
        ends = [f"long sui {calm} più calmi"] if calm else []
        ends += [f"short sui {agitated} più agitati"] if agitated else []
        ranked_by = f"volatilità a {whole_of(values, VOLATILITY_PERIOD)} giorni"
        return ranked_by, "va " + " e ".join(ends) if ends else "non apre posizioni"

    def beyond_assets(self) -> StrategyParameterError:
        return CalmAndAgitatedBeyondAssetsError(CALM)
