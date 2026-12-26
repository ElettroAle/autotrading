"""R1.1.9: the api refuses a start time with an interval that neither divides a day nor is a multiple of it, leaving
the version in force (ADR orario-fisso-dei-cicli-sulla-griglia-dall-epoca); the use cases of the api run on the fake
adapters.
"""

import pytest
from pytest_bdd import parsers, scenarios, then, when

from autotrading.domain.flows.flow import Flow
from tests.support.flows import scenario_catalog
from tests.support.lifecycle_steps import Lifecycle, add_flow, flow_named, modify
from tests.support.platform import Platform

scenarios(
    "E1-flussi-autonomi/F1.1-flussi-di-trading/R1.1.9-orario-fisso-dei-cicli/api/R1.1.9-orario-fisso-dei-cicli.feature"
)


class Saving:
    """The platform of the flow the user saves, the flow as it was before, and the refusal of the saving."""

    def __init__(self, platform: Platform) -> None:
        self.platform = platform
        self.lifecycle = Lifecycle()
        self.before: Flow | None = None


@pytest.fixture
def platform() -> Platform:
    platform = Platform()
    platform.model_catalog = scenario_catalog()
    return platform


@pytest.fixture
def saving(platform: Platform) -> Saving:
    return Saving(platform)


@when(
    parsers.re(
        r'^"(?P<user>[^"]+)" salva "(?P<flow>[^"]+)" con intervallo (?P<minutes>\d+) minuti e orario di partenza '
        r"(?P<time>\d\d:\d\d) UTC$"
    )
)
def save_with_start_time(saving: Saving, user: str, flow: str, minutes: str, time: str) -> None:
    saving.before = add_flow(saving.platform, saving.lifecycle, user, flow)
    modify(saving.platform, saving.lifecycle, user, flow, cycle_minutes=int(minutes), cycle_start_time=time)


@then(parsers.re(r'^il salvataggio è rifiutato con motivo "(?P<reason>[^"]+)"$'))
def saving_refused(saving: Saving, reason: str) -> None:
    assert str(saving.lifecycle.error) == reason
    assert saving.before is not None
    kept = flow_named(saving.platform, saving.lifecycle.user, saving.before.name.value)
    assert kept.configuration == saving.before.configuration
