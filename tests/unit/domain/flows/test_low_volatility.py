"""The low volatility: long on the calmest assets of the flow and short on the most agitated (R7.2.7)."""

from decimal import Decimal

from autotrading.domain.flows.classic_strategy import DailyVolatility, StrategyCycle
from autotrading.domain.flows.classic_strategy_setup import ClassicStrategySetup
from autotrading.domain.flows.recorded_decision import DecisionAction
from autotrading.domain.flows.source_data import SourceData
from autotrading.domain.flows.strategy_decision import RankCategory, StrategyDecision
from autotrading.domain.flows.trade_side import TradeSide

VALUE = "tendenza.volatilita_30g"
VOLATILITIES = {"A": "8", "B": "1.5", "C": "3", "D": "12", "E": "4", "F": "2"}
ASSETS = tuple(VOLATILITIES)


def strategy(**given: str | None) -> ClassicStrategySetup:
    return ClassicStrategySetup.of("bassa_volatilita", {"calmi": "2", "agitati": "2", **given}, None)


def decide(values: dict[str, str] = VOLATILITIES, positions: dict[str, TradeSide] | None = None) -> StrategyDecision:
    data = tuple(SourceData("indicatori", "Hyperliquid", 5, asset, {VALUE: value}) for asset, value in values.items())
    return strategy().decide(StrategyCycle(ASSETS, data, positions or {}))


def test_reads_the_daily_volatility_of_the_days_of_the_strategy() -> None:
    [source] = strategy(giorni_volatilita="14").sources

    assert (source.name, source.reading) == ("indicatori", DailyVolatility(14))


def test_goes_long_on_the_calmest_and_short_on_the_most_agitated() -> None:
    decision = decide()

    assert [(each.asset, each.place, each.category) for each in decision.assets] == [
        ("B", 1, RankCategory.STRONG),
        ("F", 2, RankCategory.STRONG),
        ("C", 3, RankCategory.NEUTRAL),
        ("E", 4, RankCategory.NEUTRAL),
        ("A", 5, RankCategory.WEAK),
        ("D", 6, RankCategory.WEAK),
    ]
    assert decision.value_label == "volatilità 30g"
    assert decision.assets[0].reason == "posto 1 su 6, volatilità 30g 1,5%: calmo, senza posizione, apre long"
    assert decision.assets[5].reason == "posto 6 su 6, volatilità 30g 12%: agitato, senza posizione, apre short"


def test_reverses_an_asset_that_turns_agitated() -> None:
    decision = decide(positions={"D": TradeSide.LONG})

    assert decision.assets[5].action is DecisionAction.REVERSE


def test_keeps_everything_below_the_minimum_data() -> None:
    decision = decide({"A": "8", "B": "1.5"})

    assert {each.action for each in decision.assets} == {DecisionAction.HOLD}
    assert decision.note == "dato disponibile per 2 asset su 6, sotto il minimo del 50%: mantiene"


def test_sums_itself_up_and_opens_with_its_stop() -> None:
    configured = strategy()

    assert configured.summary(6, 1440) == (
        "Ogni 24 ore mette in classifica i 6 asset per volatilità a 30 giorni, va long sui 2 più calmi e short sui 2 "
        "più agitati, 6% del capitale per posizione con leva 2"
    )
    assert configured.stop_loss_percent == Decimal(35)
    assert configured.take_profit_percent is None


def test_refuses_more_calm_and_agitated_than_the_assets() -> None:
    [refusal] = strategy(calmi="4", agitati="4").refusals(6, 3)

    assert (str(refusal), refusal.parameter) == ("calmi più agitati non superano gli asset del flusso", "calmi")
