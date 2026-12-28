"""How a flow decides, as the lists and the ranking of the flows show it (R7.1.1)."""

from dataclasses import replace
from decimal import Decimal

from autotrading.domain.flows.classic_strategy_setup import ClassicStrategySetup
from autotrading.domain.flows.flow_decider import FlowDecider
from autotrading.domain.flows.risk_limits import RiskLimits
from autotrading.domain.flows.strategy_kind import StrategyKind
from tests.support.flows import OPENROUTER_MODEL, a_configuration

PRESET = "14 giorni, 34 asset, 5 contro 5"
# Enough assets for the strong and the weak of the preset together.
ASSETS = tuple(f"A{index:02d}" for index in range(1, 11))


def test_a_discretionary_flow_is_decided_by_its_model_without_a_preset() -> None:
    decider = FlowDecider.of(a_configuration())

    assert decider == FlowDecider(StrategyKind.DISCRETIONARY, OPENROUTER_MODEL, None)


def test_a_classic_flow_is_decided_by_its_strategy_with_the_preset_it_started_from() -> None:
    setup = ClassicStrategySetup.of("forza_relativa", {}, PRESET)
    configuration = replace(
        a_configuration(assets=ASSETS),
        strategy_kind=StrategyKind.CLASSIC,
        classic_strategy=setup,
        model=None,
        risk_limits=RiskLimits(3, Decimal(10)),
    )

    decider = FlowDecider.of(configuration)

    assert decider == FlowDecider(StrategyKind.CLASSIC, setup.name, PRESET)
