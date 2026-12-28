import threading
from dataclasses import replace
from decimal import Decimal

import pytest
from pytest_bdd import given, then, when

from autotrading.application.flows.compare_flow_versions import CompareFlowVersionsCommand
from autotrading.application.flows.get_flow_version import GetFlowVersionCommand
from autotrading.domain.flows.configuration_difference import ConfigurationDifference
from autotrading.domain.flows.cycle_record import CycleOutcome
from autotrading.domain.flows.errors import ExposureLimitRequiredError
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.trade_side import TradeSide
from tests.fakes.flow_repository import InMemoryFlowRepositoryAdapter
from tests.fakes.model_call import HELD_SECONDS
from tests.support.activity import a_position, an_activity
from tests.support.asset_removal import AssetRemoval
from tests.support.attribution import amount, step
from tests.support.flow_cycles import FlowCycles
from tests.support.flow_steps import *  # noqa: F403 - the steps of flow creation, shared by the features
from tests.support.flow_steps import names, provider_key_registered
from tests.support.flows import ANTHROPIC_MODEL, OPENROUTER_MODEL, account_id_of
from tests.support.lifecycle_steps import *  # noqa: F403 - the steps of the life of a flow, shared by the features
from tests.support.lifecycle_steps import Lifecycle, add_flow, flow_named, modify, put_in_status
from tests.support.platform import Platform
from tests.support.steps import quoted


class Exposures:
    """The configuration version of the flow before the change the scenario makes."""

    def __init__(self) -> None:
        self.version_before = 0


class Comparison:
    def __init__(self) -> None:
        self.differences: tuple[ConfigurationDifference, ...] = ()


@pytest.fixture(name="flow_cycles")
def flow_cycles_of_the_worker() -> FlowCycles:
    return FlowCycles()


@pytest.fixture
def platform(flow_cycles: FlowCycles) -> Platform:
    return flow_cycles.platform


@pytest.fixture
def comparison() -> Comparison:
    return Comparison()


@pytest.fixture
def exposures() -> Exposures:
    return Exposures()


@given(
    quoted('che "{user}" ha il flusso "{name}" attivo con asset "{assets}" e modello "{model}" alla versione {version}')
)
def active_flow(
    platform: Platform, lifecycle: Lifecycle, user: str, name: str, *, assets: str, model: str, version: str
) -> None:
    # The keys of both providers the scenarios name: a model is usable only with the key of its provider (R1.4.1).
    provider_key_registered(platform, user, "openrouter")
    provider_key_registered(platform, user, "anthropic")
    flow = add_flow(platform, lifecycle, user, name, assets=names(assets))
    put_in_status(platform, user, name, FlowStatus.ACTIVE)
    assert (flow.configuration.assigned_model.name, flow.configuration.version) == (model, int(version))


@given(quoted('che il flusso "{name}" ha la versione {version} con modello "{model}"'))
def second_version(platform: Platform, lifecycle: Lifecycle, name: str, version: str, model: str) -> None:
    modify(platform, lifecycle, lifecycle.user, name, model=model)
    assert flow_named(platform, lifecycle.user, name).configuration.version == int(version)


@given(quoted('che il flusso "{name}" ha la versione {version} con il system prompt "{prompt}"'))
def version_with_system_prompt(platform: Platform, lifecycle: Lifecycle, name: str, version: str, prompt: str) -> None:
    modify(platform, lifecycle, lifecycle.user, name, system_prompt=prompt)
    assert flow_named(platform, lifecycle.user, name).configuration.version == int(version)


@when(quoted('"{user}" confronta le versioni {first} e {second} del flusso "{name}"'))
def compare(platform: Platform, comparison: Comparison, user: str, *, first: str, second: str, name: str) -> None:
    command = CompareFlowVersionsCommand(flow_named(platform, user, name).id, int(first), int(second))
    comparison.differences = platform.use_cases_of(user).compare_flow_versions.execute(command)


@when(quoted('"{user}" modifica l\'intervallo di ciclo del flusso "{name}" in {minutes} minuti'))
def modify_interval(platform: Platform, lifecycle: Lifecycle, user: str, name: str, minutes: str) -> None:
    modify(platform, lifecycle, user, name, cycle_minutes=int(minutes))


@when(quoted('"{user}" modifica il conto del flusso "{name}"'))
def modify_account(platform: Platform, lifecycle: Lifecycle, user: str, name: str) -> None:
    modify(platform, lifecycle, user, name, account_id=account_id_of(platform, user, "test-2"))


@then(quoted('il flusso "{name}" ha la versione di configurazione {version} con modello "{model}"'))
def version_in_force(platform: Platform, lifecycle: Lifecycle, name: str, version: str, model: str) -> None:
    configuration = flow_named(platform, lifecycle.user, name).configuration
    assert (configuration.version, configuration.assigned_model.name) == (int(version), model)


@then(quoted('la versione {version} del flusso "{name}" resta consultabile con modello "{model}"'))
def previous_version(platform: Platform, lifecycle: Lifecycle, version: str, name: str, model: str) -> None:
    command = GetFlowVersionCommand(flow_named(platform, lifecycle.user, name).id, int(version))
    assert platform.use_cases_of(lifecycle.user).get_flow_version.execute(command).assigned_model.name == model


@then(quoted('il confronto riporta solo la differenza sul modello, da "{before}" a "{after}"'))
def only_the_model(comparison: Comparison, before: str, after: str) -> None:
    assert comparison.differences == (ConfigurationDifference("modello", before, after),)


@then(quoted('il confronto riporta solo la differenza sul system prompt, da "{before}" a "{after}"'))
def only_the_system_prompt(comparison: Comparison, before: str, after: str) -> None:
    assert comparison.differences == (ConfigurationDifference("system prompt", before, after),)


@then(quoted('il flusso "{name}" resta alla versione di configurazione {version}'))
def version_unchanged(platform: Platform, lifecycle: Lifecycle, name: str, version: str) -> None:
    assert flow_named(platform, lifecycle.user, name).configuration.version == int(version)


@given(quoted('che un ciclo del flusso "{name}" è in corso con la versione {version}'))
def cycle_in_progress(
    flow_cycles: FlowCycles, platform: Platform, lifecycle: Lifecycle, name: str, version: str
) -> None:
    assert flow_named(platform, lifecycle.user, name).configuration.version == int(version)
    flow_cycles.model.gate = threading.Event()
    flow_cycles.running = threading.Thread(target=flow_cycles.plan_round, daemon=True)
    flow_cycles.running.start()
    assert flow_cycles.model.entered.wait(HELD_SECONDS)


@then(quoted("il ciclo in corso si conclude con la versione {version}"))
def cycle_ends_with_version(flow_cycles: FlowCycles, version: str) -> None:
    assert flow_cycles.model.gate is not None
    flow_cycles.model.gate.set()
    assert flow_cycles.running is not None
    flow_cycles.running.join(HELD_SECONDS)
    [call] = flow_cycles.model.calls
    assert call.model == model_of_version(version)
    assert flow_cycles.records.records[-1].outcome is CycleOutcome.COMPLETED


@then(quoted('il ciclo successivo del flusso "{name}" usa la versione {version}'))
def next_cycle_uses_version(flow_cycles: FlowCycles, name: str, version: str) -> None:
    flow_cycles.model.gate = None
    flow_cycles.run(name, "10:15")
    assert flow_cycles.model.calls[-1].model == model_of_version(version)


def model_of_version(version: str) -> str:
    """The model the agent was called with: version 1 has DeepSeek, version 2 Claude."""
    return {"1": OPENROUTER_MODEL, "2": ANTHROPIC_MODEL}[version]


# ADR limite-di-esposizione-tolto-con-un-null-inviato-apposta: the scenarios of Bug 503.
@given(quoted('che "{user}" ha il flusso "{name}" con esposizione massima del margine {margin}% e del valore {value}%'))
def flow_with_both_exposures(
    platform: Platform, lifecycle: Lifecycle, exposures: Exposures, user: str, name: str, *, margin: str, value: str
) -> None:
    # The flow of the background gets both limits, as the user would set them.
    modify(
        platform,
        lifecycle,
        user,
        name,
        max_margin_exposure_percent=Decimal(margin),
        max_value_exposure_percent=Decimal(value),
    )
    configuration = flow_named(platform, user, name).configuration
    assert configuration.risk_limits.max_margin_exposure_percent == Decimal(margin)
    assert configuration.risk_limits.max_value_exposure_percent == Decimal(value)
    exposures.version_before = configuration.version


@when(quoted('"{user}" modifica "{name}" togliendo l\'esposizione massima del valore'))
def remove_value_exposure(platform: Platform, lifecycle: Lifecycle, user: str, name: str) -> None:
    modify(platform, lifecycle, user, name, remove_max_value_exposure=True)


@when(quoted('"{user}" modifica "{name}" togliendo entrambi i limiti di esposizione'))
def remove_both_exposures(platform: Platform, lifecycle: Lifecycle, user: str, name: str) -> None:
    modify(platform, lifecycle, user, name, remove_max_margin_exposure=True, remove_max_value_exposure=True)


@when(quoted('"{user}" modifica solo le istruzioni di "{name}"'))
def modify_instructions_only(platform: Platform, lifecycle: Lifecycle, user: str, name: str) -> None:
    modify(platform, lifecycle, user, name, instructions="solo trend chiari")


@then(quoted('la nuova versione di "{name}" ha esposizione massima del margine {margin}% e nessun limite sul valore'))
def new_version_without_value_exposure(
    platform: Platform, lifecycle: Lifecycle, exposures: Exposures, name: str, margin: str
) -> None:
    configuration = flow_named(platform, lifecycle.user, name).configuration
    assert configuration.version == exposures.version_before + 1
    assert (
        configuration.risk_limits.max_margin_exposure_percent,
        configuration.risk_limits.max_value_exposure_percent,
    ) == (Decimal(margin), None)


@then(quoted('la nuova versione di "{name}" ha esposizione massima del margine {margin}% e del valore {value}%'))
def new_version_with_both_exposures(
    platform: Platform, lifecycle: Lifecycle, exposures: Exposures, name: str, *, margin: str, value: str
) -> None:
    configuration = flow_named(platform, lifecycle.user, name).configuration
    assert configuration.version == exposures.version_before + 1
    assert (
        configuration.risk_limits.max_margin_exposure_percent,
        configuration.risk_limits.max_value_exposure_percent,
    ) == (Decimal(margin), Decimal(value))


@then("la modifica viene rifiutata perché serve almeno un limite di esposizione")
def refused_without_exposure(lifecycle: Lifecycle) -> None:
    assert isinstance(lifecycle.error, ExposureLimitRequiredError)


# ADR riconciliazione-prima-di-togliere-un-asset-dal-flusso: the scenarios of Bug 834.
def removal_of(platform: Platform, user: str) -> AssetRemoval:
    """The ledger and the orders of the platform, recorded as the worker records them."""
    flows = InMemoryFlowRepositoryAdapter(platform.flows, platform.tenant_of(user))
    return AssetRemoval(flows, platform.account_activity, platform.platform_orders, platform.ledger)


def flow_owning(platform: Platform, user: str, asset: str) -> Flow:
    (owner,) = (flow for flow in platform.use_cases_of(user).list_flows.execute() if asset in flow.configuration.assets)
    return owner


@given(step(r'che il flusso "{flow}" ha aperto uno short di {a} "{asset}" registrato tra le sue operazioni'))
def short_recorded(platform: Platform, lifecycle: Lifecycle, flow: str, a: str, asset: str) -> None:
    owner = flow_named(platform, lifecycle.user, flow)
    account_id = owner.assigned_account_id
    removal_of(platform, lifecycle.user).opened(account_id, owner.id, asset, -amount(a))
    position = replace(a_position(asset, size=amount(a)), side=TradeSide.SHORT)
    platform.account_activity.activities[account_id] = an_activity(positions=(position,))
    assert platform.ledger.totals_of((owner.id,))[owner.id].expected(asset) == -amount(a)


@given(
    step(
        r'che "anna" ha chiuso a mano la posizione "{asset}" con un profitto di {a} USDC prima della riconciliazione'
        r" del conto"
    )
)
def closed_by_hand(platform: Platform, lifecycle: Lifecycle, asset: str, a: str) -> None:
    owner = flow_owning(platform, lifecycle.user, asset)
    removal_of(platform, lifecycle.user).closed_by_hand(owner.assigned_account_id, owner.id, asset, amount(a))
    platform.account_activity.activities[owner.assigned_account_id] = an_activity()


@given(
    step(
        r'che la posizione "{asset}" non compare più sul conto ma l\'exchange non ha ancora pubblicato la sua chiusura'
    )
)
def closing_not_yet_published(platform: Platform, lifecycle: Lifecycle, asset: str) -> None:
    account_id = flow_owning(platform, lifecycle.user, asset).assigned_account_id
    platform.account_activity.activities[account_id] = an_activity()


@then(quoted('il flusso "{name}" ha la versione di configurazione {version} con asset "{assets}"'))
def version_with_assets(platform: Platform, lifecycle: Lifecycle, name: str, version: str, assets: str) -> None:
    configuration = flow_named(platform, lifecycle.user, name).configuration
    assert (configuration.version, configuration.assets) == (int(version), names(assets))


@then(step(r'il PnL realizzato del flusso "{flow}" è {a} USDC'))
def realized_pnl_of(platform: Platform, lifecycle: Lifecycle, flow: str, a: str) -> None:
    owner = flow_named(platform, lifecycle.user, flow)
    assert platform.ledger.totals_of((owner.id,))[owner.id].realized_pnl == amount(a)


@then(quoted('il flusso "{name}" non aspetta più una posizione su "{asset}"'))
def no_position_expected(platform: Platform, lifecycle: Lifecycle, name: str, asset: str) -> None:
    flow = flow_named(platform, lifecycle.user, name)
    assert platform.ledger.totals_of((flow.id,))[flow.id].expected(asset) == 0
