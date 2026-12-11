"""R1.5.6: a flow chooses how its openings and closings go to the exchange, at market or at limit with a wait (ADR
esecuzione-a-limite-nella-configurazione-del-flusso); the steps are shared by every file of the requirement.
"""

from dataclasses import dataclass, replace
from decimal import Decimal

import pytest
from pytest_bdd import given, then, when

from autotrading.application.flows.create_flow import ExecutionRequest
from autotrading.domain.flows.execution_mode import ExecutionMode
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_status import FlowStatus
from tests.support.flow_steps import provider_key_registered, valid_command
from tests.support.flows import account_id_of, scenario_catalog
from tests.support.lifecycle_steps import *  # noqa: F403 - the steps of the life of a flow, shared by the features
from tests.support.lifecycle_steps import Lifecycle, flow_named, modify, put_in_status
from tests.support.platform import Platform
from tests.support.steps import quoted

# The flows a scenario adds beside the one of the background: each on an account of its own, so the capital and the
# asset of the first stay taken.
OTHER_ACCOUNT = "test-2"
NEW_FLOW = "Gamma"


@dataclass(frozen=True, slots=True)
class BestPrices:
    """The best price of each side of the book of an asset, as the background gives it."""

    asset: str
    bid: Decimal
    ask: Decimal


@dataclass
class LimitExecutionSteps:
    """The book of the background and the flow the scenario created."""

    book: BestPrices | None = None
    created: Flow | None = None


@pytest.fixture
def platform() -> Platform:
    platform = Platform()
    platform.model_catalog = scenario_catalog()
    return platform


@pytest.fixture
def execution() -> LimitExecutionSteps:
    return LimitExecutionSteps()


def mode_of(label: str) -> ExecutionMode:
    """The execution the scenarios name with the words of the user."""
    (mode,) = [mode for mode in ExecutionMode if mode.label == label]
    return mode


def create_flow(platform: Platform, user: str, name: str, **parts: object) -> Flow:
    # Every flow needs a model, and a model is usable only with the key of its provider (R1.4.1).
    if not platform.use_cases_of(user).list_provider_keys.execute():
        provider_key_registered(platform, user, "openrouter")
    command = replace(valid_command(platform, user, name), **parts)  # type: ignore[arg-type]  # each step names its parts
    return platform.use_cases_of(user).create_flow.execute(command)


@given(
    quoted(
        'che "{user}" ha un flusso "{name}" attivo con ciclo di {minutes} minuti, capitale {capital} USDC e stop '
        "predefinito {stop}%"
    )
)
def active_flow(
    platform: Platform, lifecycle: Lifecycle, user: str, name: str, *, minutes: str, capital: str, stop: str
) -> None:
    lifecycle.user = user
    create_flow(
        platform,
        user,
        name,
        cycle_minutes=int(minutes),
        allocated_capital=Decimal(capital),
        default_stop_loss_percent=Decimal(stop),
    )
    put_in_status(platform, user, name, FlowStatus.ACTIVE)


@given(
    quoted(
        "che il miglior prezzo in acquisto di {asset} è {bid} USDC e il miglior prezzo in vendita è {ask} USDC",
    )
)
def best_prices(execution: LimitExecutionSteps, asset: str, bid: str, ask: str) -> None:
    execution.book = BestPrices(asset, Decimal(bid), Decimal(ask))


@given(quoted('che "{user}" ha un flusso "{name}" con ciclo di {minutes} minuti'))
def flow_with_cycle(platform: Platform, user: str, name: str, minutes: str) -> None:
    account_id = account_id_of(platform, user, OTHER_ACCOUNT)
    create_flow(platform, user, name, account_id=account_id, cycle_minutes=int(minutes))


@given(quoted('che "{name}" ha esecuzione "{mode}" con tempo di attesa {minutes} minuti'))
def flow_with_execution(platform: Platform, lifecycle: Lifecycle, name: str, mode: str, minutes: str) -> None:
    modify(platform, lifecycle, lifecycle.user, name, execution=ExecutionRequest(mode_of(mode), int(minutes)))
    configuration = flow_named(platform, lifecycle.user, name).configuration
    assert (configuration.execution, configuration.limit_wait_minutes) == (mode_of(mode), int(minutes))


@when(quoted('"{user}" crea un flusso senza indicare l\'esecuzione'))
def create_without_execution(platform: Platform, execution: LimitExecutionSteps, user: str) -> None:
    account_id = account_id_of(platform, user, OTHER_ACCOUNT)
    execution.created = create_flow(platform, user, NEW_FLOW, account_id=account_id)


@when(quoted('"{user}" imposta l\'esecuzione di "{name}" a "{mode}" senza indicare il tempo di attesa'))
def set_execution(platform: Platform, lifecycle: Lifecycle, user: str, name: str, mode: str) -> None:
    modify(platform, lifecycle, user, name, execution=ExecutionRequest(mode_of(mode)))


@when(quoted('"{user}" imposta l\'esecuzione di "{name}" a "{mode}" con tempo di attesa {minutes} minuti'))
def set_execution_with_wait(
    platform: Platform, lifecycle: Lifecycle, user: str, name: str, *, mode: str, minutes: str
) -> None:
    modify(platform, lifecycle, user, name, execution=ExecutionRequest(mode_of(mode), int(minutes)))


@when(quoted('"{user}" porta il ciclo di "{name}" a {minutes} minuti senza cambiare il tempo di attesa'))
def shorten_cycle(platform: Platform, lifecycle: Lifecycle, user: str, name: str, minutes: str) -> None:
    modify(platform, lifecycle, user, name, cycle_minutes=int(minutes))


@then(quoted('l\'esecuzione del flusso è "{mode}"'))
def execution_of_created(execution: LimitExecutionSteps, mode: str) -> None:
    assert execution.created is not None
    assert execution.created.configuration.execution.label == mode


@then("il tempo di attesa non ha valore")
def no_wait(execution: LimitExecutionSteps) -> None:
    assert execution.created is not None
    assert execution.created.configuration.limit_wait_minutes is None


@then(quoted('il tempo di attesa di "{name}" è {minutes} minuti'))
def wait_of(platform: Platform, lifecycle: Lifecycle, name: str, minutes: str) -> None:
    assert lifecycle.error is None
    assert flow_named(platform, lifecycle.user, name).configuration.limit_wait_minutes == int(minutes)
