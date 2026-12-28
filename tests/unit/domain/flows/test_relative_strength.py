"""The relative strength: the ranking of the assets by the change of their price and the decision on each (R7.2.5)."""

from decimal import Decimal

from autotrading.domain.flows.classic_strategy import StrategyCycle
from autotrading.domain.flows.classic_strategy_setup import ClassicStrategySetup
from autotrading.domain.flows.recorded_decision import DecisionAction
from autotrading.domain.flows.source_data import SourceData
from autotrading.domain.flows.strategy_decision import RankCategory, StrategyDecision
from autotrading.domain.flows.trade_intent import CloseIntent, HoldIntent, OpenIntent, ReverseIntent
from autotrading.domain.flows.trade_side import TradeSide

HOURS_VALUE = "tendenza.variazione_336h"
CHANGES = {"A": "20", "B": "10", "C": "5", "D": "0", "E": "-5", "F": "-15"}
ASSETS = tuple(CHANGES)


def strategy(**given: str | None) -> ClassicStrategySetup:
    return ClassicStrategySetup.of("forza_relativa", {"forti": "2", "deboli": "2", **given}, None)


def indicators(asset: str, value: str, key: str = HOURS_VALUE) -> SourceData:
    return SourceData("indicatori", "Hyperliquid", 5, asset, {key: value})


def decide(
    configured: ClassicStrategySetup,
    changes: dict[str, str] = CHANGES,
    positions: dict[str, TradeSide] | None = None,
    assets: tuple[str, ...] = ASSETS,
    extra: tuple[SourceData, ...] = (),
) -> StrategyDecision:
    data = (*(indicators(asset, value) for asset, value in changes.items()), *extra)
    return configured.decide(StrategyCycle(assets, data, positions or {}))


def by_asset(decision: StrategyDecision) -> dict[str, tuple[RankCategory, DecisionAction, str]]:
    return {each.asset: (each.category, each.action, each.reason) for each in decision.assets}


class TestRanking:
    def test_goes_long_on_the_strongest_and_short_on_the_weakest(self) -> None:
        decision = decide(strategy())

        assert [(each.asset, each.place, each.category) for each in decision.assets] == [
            ("A", 1, RankCategory.STRONG),
            ("B", 2, RankCategory.STRONG),
            ("C", 3, RankCategory.NEUTRAL),
            ("D", 4, RankCategory.NEUTRAL),
            ("E", 5, RankCategory.WEAK),
            ("F", 6, RankCategory.WEAK),
        ]
        assert decision.strategy == "Forza relativa"
        assert decision.value_label == "variazione 336h"
        assert decision.note is None

    def test_gives_place_value_and_category_in_the_reason(self) -> None:
        reasons = by_asset(decide(strategy()))

        assert reasons["A"][2] == "posto 1 su 6, variazione 336h +20,0%: forte, senza posizione, apre long"
        assert reasons["F"][2] == "posto 6 su 6, variazione 336h -15,0%: debole, senza posizione, apre short"
        assert reasons["C"][2] == "posto 3 su 6, variazione 336h +5,0%: neutro, senza posizione, mantiene"

    def test_orders_the_same_value_alphabetically(self) -> None:
        decision = decide(strategy(forti="1", deboli="0"), {"B": "5", "A": "5"}, assets=("B", "A"))

        assert [each.asset for each in decision.assets] == ["A", "B"]

    def test_opens_with_the_quota_and_the_leverage_of_the_strategy(self) -> None:
        intent = decide(strategy(quota="6", leva="2")).assets[0].intent

        assert isinstance(intent, OpenIntent)
        assert (intent.side, intent.margin_fraction, intent.leverage) == (TradeSide.LONG, Decimal("0.06"), 2)

    def test_keeps_a_position_on_its_side_and_reverses_one_on_the_other(self) -> None:
        positions = {"A": TradeSide.LONG, "B": TradeSide.SHORT, "E": TradeSide.SHORT, "F": TradeSide.LONG}
        decided = decide(strategy(), positions=positions)
        reasons = by_asset(decided)

        assert reasons["A"][1:] == (
            DecisionAction.HOLD,
            "posto 1 su 6, variazione 336h +20,0%: forte, già long, mantiene",
        )
        assert reasons["B"][1] is DecisionAction.REVERSE
        assert reasons["E"][1] is DecisionAction.HOLD
        assert reasons["F"][1:] == (
            DecisionAction.REVERSE,
            "posto 6 su 6, variazione 336h -15,0%: debole, in long, inverte",
        )
        assert isinstance(decided.assets[1].intent, ReverseIntent)

    def test_closes_a_neutral_position_beyond_the_exit_band(self) -> None:
        decided = decide(strategy(), positions={"C": TradeSide.LONG, "D": TradeSide.SHORT})

        assert by_asset(decided)["C"][1:] == (
            DecisionAction.CLOSE,
            "posto 3 su 6, variazione 336h +5,0%: neutro, in long, chiude",
        )
        assert isinstance(decided.assets[2].intent, CloseIntent)
        assert by_asset(decided)["D"][1] is DecisionAction.CLOSE

    def test_keeps_a_neutral_position_within_the_exit_band(self) -> None:
        decided = decide(strategy(fascia_uscita="1"), positions={"C": TradeSide.LONG, "D": TradeSide.SHORT})

        assert by_asset(decided)["C"][1:] == (
            DecisionAction.HOLD,
            "posto 3 su 6, variazione 336h +5,0%: neutro, già long, nella fascia di uscita, mantiene",
        )
        assert by_asset(decided)["D"][1] is DecisionAction.HOLD

    def test_works_only_long_without_weak(self) -> None:
        categories = {each.asset: each.category for each in decide(strategy(deboli="0")).assets}

        assert categories["F"] is RankCategory.NEUTRAL

    def test_leaves_out_of_the_ranking_an_asset_without_a_value_keeping_its_position(self) -> None:
        changes = {**CHANGES, "F": "non disponibile"}
        decided = decide(strategy(dato_minimo="10"), changes, positions={"F": TradeSide.SHORT})
        out = decided.assets[-1]

        assert (out.asset, out.place, out.category, out.position) == ("F", None, RankCategory.UNRANKED, TradeSide.SHORT)
        assert out.reason == "fuori classifica: variazione 336h non disponibile, mantiene"
        assert isinstance(out.intent, HoldIntent)

    def test_reads_only_the_values_of_the_indicators_on_an_asset(self) -> None:
        others = (
            SourceData("sentiment", "alternative.me", 5, "C", {HOURS_VALUE: "99"}),
            SourceData("indicatori", "Hyperliquid", 5, None, {HOURS_VALUE: "99"}),
            SourceData("indicatori", "Hyperliquid", 5, "C", {"altro": "99"}),
            indicators("D", "Infinity"),
        )
        decided = decide(
            strategy(forti="1", deboli="0", dato_minimo="10"), {"A": "1"}, assets=("A", "C", "D"), extra=others
        )

        assert [each.category for each in decided.assets] == [
            RankCategory.STRONG,
            RankCategory.UNRANKED,
            RankCategory.UNRANKED,
        ]

    def test_keeps_everything_below_the_minimum_data(self) -> None:
        decided = decide(strategy(), {"A": "20", "B": "10"}, positions={"A": TradeSide.LONG})

        note = "dato disponibile per 2 asset su 6, sotto il minimo del 50%: mantiene"
        assert decided.note == note
        assert {each.action for each in decided.assets} == {DecisionAction.HOLD}
        assert decided.assets[0].reason == note
        assert decided.assets[0].value == Decimal(20)

    def test_reads_a_period_beyond_the_hours_on_whole_days(self) -> None:
        configured = strategy(periodo_ore="2160", forti="1", deboli="0", dato_minimo="10")
        data = (indicators("A", "3", "tendenza.variazione_90g"),)

        decided = configured.decide(StrategyCycle(("A",), data, {}))

        assert decided.assets[0].category is RankCategory.STRONG

    def test_records_its_decisions_without_confidence(self) -> None:
        decided = decide(strategy())
        recorded = decided.recorded[0]

        assert (recorded.asset, recorded.confidence, recorded.direction) == ("A", None, TradeSide.LONG)
        assert recorded.motive == decided.assets[0].reason
        assert len(decided.intents) == len(ASSETS)
        assert decided.recorded[2].direction is None


class TestSummary:
    def test_sums_the_strategy_up_in_one_sentence(self) -> None:
        assert strategy(forti="5", deboli="5").summary(34, 1440) == (
            "Ogni 24 ore mette in classifica i 34 asset per variazione a 336 ore, va long sui 5 più forti e short sui "
            "5 più deboli, 6% del capitale per posizione con leva 2"
        )

    def test_says_the_interval_and_the_sides_as_they_are(self) -> None:
        assert strategy(deboli="0").summary(0, 15).startswith("Ogni 15 minuti mette in classifica gli asset")
        assert "va long sui 2 più forti," in strategy(deboli="0").summary(0, 60)
        assert strategy(deboli="0").summary(0, 60).startswith("Ogni ora")
        assert "va short sui 2 più deboli," in strategy(forti="0").summary(0, 60)
        assert "non apre posizioni" in strategy(forti="0", deboli="0").summary(0, 60)
