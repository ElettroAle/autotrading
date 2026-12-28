"""The scenarios of R7.1.1 that the API realizes: versions, list and duplication of the flows that decide with a
classic strategy (ADR tipo-di-strategia-e-forza-relativa-deterministica).
"""

from dataclasses import dataclass, field
from decimal import Decimal

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from autotrading.application.flows.compare_flow_versions import CompareFlowVersionsCommand
from autotrading.application.flows.duplicate_flow import DuplicateFlowCommand
from autotrading.domain.flows.configuration_difference import ConfigurationDifference
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.strategy_kind import StrategyKind
from tests.support.classic_strategy_steps import (
    SIX_ASSETS,
    change_strategy,
    classic_platform,
    create_classic,
    flow_named,
)
from tests.support.flow_steps import provider_key_registered
from tests.support.flows import account_id_of
from tests.support.lifecycle_steps import Lifecycle, add_flow
from tests.support.platform import Platform
from tests.support.steps import quoted

scenarios(
    "E7-tipi-di-strategia-e-catena-decisionale/F7.1-tipi-di-strategia-e-strategia-a-regole/R7.1.1-tipo-di-strategia-del-flusso/api/R7.1.1-tipo-di-strategia-del-flusso.feature"
)

KINDS = {kind.label: kind for kind in StrategyKind}


@dataclass
class Strategies:
    user: str = "anna"
    differences: tuple[ConfigurationDifference, ...] = ()
    listed: list[Flow] = field(default_factory=list)
    copy: Flow | None = None


@pytest.fixture
def platform() -> Platform:
    return classic_platform()


@pytest.fixture
def lifecycle() -> Lifecycle:
    return Lifecycle()


@pytest.fixture
def strategies() -> Strategies:
    return Strategies()


def shown(difference: ConfigurationDifference) -> str:
    """A difference as the list of the versions shows it."""
    return f"{difference.part} {difference.before} → {difference.after}"


# Given


@given(parsers.re(r'^che "(?P<user>[^"]+)" ha il conto simulato "(?P<account>[^"]+)" con (?P<balance>\d+) di saldo$'))
def simulated_account(platform: Platform, strategies: Strategies, user: str, account: str, balance: str) -> None:
    account_id_of(platform, user, account, Decimal(balance))
    strategies.user = user


@given(quoted('che il flusso "{flow}" con la strategia "Forza relativa" ha portato i forti da {before} a {after}'))
def strong_changed(platform: Platform, strategies: Strategies, flow: str, before: str, after: str) -> None:
    created = create_classic(platform, strategies.user, flow, {"forti": before, "deboli": "1"}, assets=SIX_ASSETS)
    change_strategy(platform, strategies.user, created, {"forti": after})


@given(
    quoted(
        'che "{user}" ha il flusso discrezionale "{discretionary}" '
        'e il flusso "{classic}" con la strategia "Forza relativa"'
    )
)
def one_flow_of_each_kind(
    platform: Platform, lifecycle: Lifecycle, user: str, discretionary: str, classic: str
) -> None:
    provider_key_registered(platform, user, "openrouter")
    add_flow(platform, lifecycle, user, discretionary)
    create_classic(platform, user, classic, {"forti": "1", "deboli": "1"}, assets=("SOL", "XRP"))


@given(quoted('che il flusso "{flow}" ha la strategia "Forza relativa" con {strong} forti'))
def flow_with_strong(platform: Platform, strategies: Strategies, flow: str, strong: str) -> None:
    create_classic(platform, strategies.user, flow, {"forti": strong, "deboli": "1"}, assets=SIX_ASSETS)


# When


@when(quoted('"{user}" apre le versioni di "{flow}"'))
def open_versions(platform: Platform, strategies: Strategies, user: str, flow: str) -> None:
    current = flow_named(platform, user, flow)
    version = current.configuration.version
    command = CompareFlowVersionsCommand(current.id, version - 1, version)
    strategies.differences = platform.use_cases_of(user).compare_flow_versions.execute(command)


@when(quoted('"{user}" filtra l\'elenco dei flussi per il tipo "{kind}"'))
def filter_by_kind(platform: Platform, strategies: Strategies, user: str, kind: str) -> None:
    strategies.listed = platform.use_cases_of(user).list_flows.execute(kind=KINDS[kind])


@when(quoted('"{user}" duplica "{flow}"'))
def duplicate(platform: Platform, strategies: Strategies, user: str, flow: str) -> None:
    original = flow_named(platform, user, flow)
    strategies.copy = platform.use_cases_of(user).duplicate_flow.execute(DuplicateFlowCommand(original.id))


# Then


@then(quoted('la versione nuova mostra "{difference}"'))
def new_version_shows(strategies: Strategies, difference: str) -> None:
    assert difference in [shown(each) for each in strategies.differences], strategies.differences


@then(quoted('l\'elenco mostra solo "{flow}" con l\'etichetta "{kind}" e la strategia "{strategy}"'))
def only_classic_listed(strategies: Strategies, flow: str, kind: str, strategy: str) -> None:
    [listed] = strategies.listed
    configuration = listed.configuration
    assert (listed.name.value, configuration.strategy_kind.label, configuration.decider) == (flow, kind, strategy)


@then(quoted('la copia ha la strategia "{strategy}" con {strong} forti'))
def copy_has_strategy(strategies: Strategies, strategy: str, strong: str) -> None:
    assert strategies.copy is not None
    setup = strategies.copy.configuration.assigned_classic_strategy
    assert setup is not None
    assert (setup.name, setup.values["forti"]) == (strategy, Decimal(strong))
    assert strategies.copy.configuration.model is None
