"""The classic strategy of a configuration as the API and the MCP tools show it (R7.1.1)."""

from dataclasses import replace
from decimal import Decimal

from autotrading.domain.flows.classic_strategy_overview import ClassicStrategyOverview
from autotrading.domain.flows.classic_strategy_setup import ClassicStrategySetup, ExposureCaps
from autotrading.domain.flows.flow_configuration import FlowConfiguration
from autotrading.domain.flows.risk_limits import RiskLimits
from autotrading.domain.flows.strategy_kind import StrategyKind
from autotrading.domain.flows.strategy_parameter import value_text
from tests.support.flows import a_configuration

RELATIVE_STRENGTH = "forza_relativa"
PRESET = "14 giorni, 34 asset, 5 contro 5"
# Enough assets for the strong and the weak of the preset together.
ASSETS = tuple(f"A{index:02d}" for index in range(1, 11))


def classic(setup: ClassicStrategySetup) -> FlowConfiguration:
    return replace(
        a_configuration(assets=ASSETS),
        strategy_kind=StrategyKind.CLASSIC,
        classic_strategy=setup,
        model=None,
        risk_limits=RiskLimits(3, Decimal(10)),
    )


def test_a_configuration_without_a_classic_strategy_has_no_overview() -> None:
    assert ClassicStrategyOverview.of(a_configuration()) is None


def test_a_classic_configuration_shows_its_strategy_parameters_summary_and_warnings() -> None:
    setup = ClassicStrategySetup.of(RELATIVE_STRENGTH, {"forti": "4"}, PRESET)
    configuration = classic(setup)

    overview = ClassicStrategyOverview.of(configuration)

    assert overview == ClassicStrategyOverview(
        strategy=RELATIVE_STRENGTH,
        name=setup.name,
        parameters={key: value_text(value) for key, value in setup.values.items()},
        preset=PRESET,
        modified=True,
        summary=setup.summary(len(ASSETS), configuration.cycle_interval.minutes),
        warnings=setup.warnings(ExposureCaps.of(configuration.risk_limits)),
    )
    assert overview.parameters["forti"] == "4"
