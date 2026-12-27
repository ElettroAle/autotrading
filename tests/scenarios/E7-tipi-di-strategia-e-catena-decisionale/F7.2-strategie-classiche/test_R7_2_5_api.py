"""The scenario of R7.2.5 that the API realizes: the parameters of the relative strength are checked against the assets
of the flow when it is saved (ADR tipo-di-strategia-e-forza-relativa-deterministica).
"""

from dataclasses import dataclass, field
from decimal import Decimal

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from autotrading.domain.errors import AutotradingError
from tests.support.classic_strategy_flows import RELATIVE_STRENGTH_FLOW, background_parameters, quoted_names
from tests.support.classic_strategy_steps import change_strategy, classic_platform, create_classic, flow_named
from tests.support.platform import HYPERLIQUID, Platform
from tests.support.steps import quoted

scenarios(
    "E7-tipi-di-strategia-e-catena-decisionale/F7.2-strategie-classiche/R7.2.5-forza-relativa/api/R7.2.5-forza-relativa.feature"
)


@dataclass
class Saving:
    user: str = ""
    parameters: dict[str, str | None] = field(default_factory=dict)
    versions_before: int = 0
    error: AutotradingError | None = None


@pytest.fixture
def platform() -> Platform:
    platform = classic_platform()
    platform.markets[HYPERLIQUID].assets = frozenset("ABCDEF")
    return platform


@pytest.fixture
def saving() -> Saving:
    return Saving()


@given(parsers.re(RELATIVE_STRENGTH_FLOW))
def planned_flow(  # noqa: PLR0917 - one argument per value of the step
    saving: Saving, user: str, flow: str, capital: str, strong: str, weak: str, quota: str, leverage: str, stop: str
) -> None:
    assert (flow, Decimal(capital)) == ("beta", Decimal(1000))
    saving.user = user
    saving.parameters = background_parameters(strong, weak, quota, leverage, stop)


@given(parsers.re(r'^che "(?P<flow>[^"]+)" ha gli asset (?P<assets>.+) senza posizioni$'))
def flow_assets(platform: Platform, saving: Saving, flow: str, assets: str) -> None:
    create_classic(platform, saving.user, flow, saving.parameters, assets=quoted_names(assets))


@given(parsers.re(r"^che le variazioni a 336 ore sono .+$"))
def changes_of_the_market() -> None:
    """What the market says does not matter to a saving."""


@when(quoted('"{user}" salva "{flow}" con {strong} forti e {weak} deboli'))
def save_with(platform: Platform, saving: Saving, user: str, flow: str, strong: str, weak: str) -> None:  # noqa: PLR0917 - one argument per value of the step
    current = flow_named(platform, user, flow)
    saving.versions_before = current.configuration.version
    try:
        change_strategy(platform, user, current, {"forti": strong, "deboli": weak})
    except AutotradingError as error:
        saving.error = error


@then(quoted('il salvataggio è rifiutato con motivo "{reason}"'))
def refused(platform: Platform, saving: Saving, reason: str) -> None:
    assert saving.error is not None
    assert str(saving.error) == reason
    assert saving.error.details == {"field": "strategy_parameters.forti"}
    assert flow_named(platform, saving.user, "beta").configuration.version == saving.versions_before
