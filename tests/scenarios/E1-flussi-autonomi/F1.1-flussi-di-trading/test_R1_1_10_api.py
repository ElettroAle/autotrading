"""R1.1.10, the flows that come to share an asset and stop sharing it, as the user creates, starts and stops them
(ADR aperture-e-chiusure-di-un-flusso-sulla-sua-quota).
"""

from decimal import Decimal

import pytest
from pytest_bdd import given, scenarios, then, when

from autotrading.application.flows.change_flow_status import ChangeFlowStatusCommand
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_action import FlowAction
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.orders.protection_kind import ProtectionKind
from tests.fakes.protection_repository import InMemoryProtectionRepositoryAdapter
from tests.support.flow_steps import *  # noqa: F403 - the steps of flow creation, shared by the features
from tests.support.flows import scenario_catalog
from tests.support.lifecycle_steps import Lifecycle, add_flow, attempt, flow_named, stop
from tests.support.platform import Platform
from tests.support.shared_positions import ASSET, WITHOUT_STOP, SharedPositions
from tests.support.steps import quoted

scenarios(
    "E1-flussi-autonomi/F1.1-flussi-di-trading/R1.1.10-piu-flussi-sullo-stesso-asset/api/R1.1.10-piu-flussi-sullo-stesso-asset.feature"
)

USER = "anna"
ACCOUNT = "principale"
VALUE = Decimal(30)


@pytest.fixture
def platform() -> Platform:
    platform = Platform()
    platform.model_catalog = scenario_catalog()
    return platform


@pytest.fixture
def lifecycle() -> Lifecycle:
    return Lifecycle()


@pytest.fixture
def positions(platform: Platform) -> SharedPositions:
    return SharedPositions(platform)


def flow(platform: Platform, name: str) -> Flow:
    return flow_named(platform, USER, name)


def start(platform: Platform, name: str) -> None:
    command = ChangeFlowStatusCommand(flow(platform, name).id, FlowAction.START)
    platform.use_cases_of(USER).change_flow_status.execute(command)


def active_flow(platform: Platform, lifecycle: Lifecycle, name: str, *assets: str) -> None:
    add_flow(platform, lifecycle, USER, name, account=ACCOUNT, assets=assets)
    start(platform, name)


def quota_size(platform: Platform, name: str) -> Decimal:
    asked = flow(platform, name)
    shares = platform.shared_assets(asked.tenant_id).shares
    share = shares.execute(asked.assigned_account_id, asked.id.value, ASSET)
    assert share is not None
    return share.size


@given(quoted('il flusso "{name}" con gli asset "{first}" e "{second}" sul conto "{account}"'))
def flow_with_assets(
    platform: Platform, lifecycle: Lifecycle, name: str, *, first: str, second: str, account: str
) -> None:
    assert account == ACCOUNT
    active_flow(platform, lifecycle, name, first, second)


@when(quoted('l\'utente crea il flusso "{name}" con l\'asset "{asset}" sullo stesso conto'))
def create_second_flow(platform: Platform, lifecycle: Lifecycle, name: str, asset: str) -> None:
    attempt(lifecycle, lambda: add_flow(platform, lifecycle, USER, name, account=ACCOUNT, assets=(asset,)))


@then("la creazione è accettata")
def creation_accepted(platform: Platform, lifecycle: Lifecycle) -> None:
    assert lifecycle.error is None
    assert flow(platform, "beta").configuration.assets == (ASSET,)


@given(quoted('"{name}" con una posizione aperta su "{asset}"'))
def flow_with_position(
    platform: Platform, lifecycle: Lifecycle, positions: SharedPositions, name: str, asset: str
) -> None:
    assert asset == ASSET
    active_flow(platform, lifecycle, name, asset)
    positions.opens(flow(platform, name), VALUE)


@when(quoted('l\'utente avvia "{name}" con l\'asset "{asset}" sullo stesso conto'))
def start_second_flow(platform: Platform, lifecycle: Lifecycle, name: str, asset: str) -> None:
    active_flow(platform, lifecycle, name, asset)


@then(quoted('la posizione aperta resta interamente di "{first}" e "{second}" parte senza quota'))
def position_stays_of_the_first(platform: Platform, positions: SharedPositions, first: str, second: str) -> None:
    held = positions.held()
    assert held is not None
    assert flow(platform, second).status is FlowStatus.ACTIVE
    assert (quota_size(platform, first), quota_size(platform, second)) == (held.size, Decimal(0))


@given(quoted('"{first}" e "{second}" con l\'asset "{asset}" in comune'), target_fixture="alfa_size")
def two_flows_sharing(
    platform: Platform,
    lifecycle: Lifecycle,
    positions: SharedPositions,
    first: str,
    *,
    second: str,
    asset: str,
) -> Decimal:
    assert asset == ASSET
    active_flow(platform, lifecycle, first, asset)
    active_flow(platform, lifecycle, second, asset)
    positions.opens(flow(platform, first), VALUE)
    alone = positions.held()
    assert alone is not None
    positions.opens(flow(platform, second), VALUE, WITHOUT_STOP)
    return alone.size


@when(quoted('"{name}" è fermato chiudendo le posizioni'))
def stop_closing(platform: Platform, lifecycle: Lifecycle, name: str) -> None:
    stop(platform, lifecycle, USER, name)
    assert lifecycle.error is None


@then(quoted("la posizione sull'exchange è la quota di \"{name}\", con il suo stop sull'exchange"))
def only_the_quota_remains(platform: Platform, positions: SharedPositions, alfa_size: Decimal, name: str) -> None:
    kept = flow(platform, name)
    held = positions.held()
    assert held is not None
    assert (held.size, quota_size(platform, name)) == (alfa_size, alfa_size)
    protections = InMemoryProtectionRepositoryAdapter(platform.protections, kept.tenant_id)
    assert [(each.flow_id, each.kind) for each in protections.placed(kept.assigned_account_id, ASSET)] == [
        (kept.id.value, ProtectionKind.STOP_LOSS)
    ]
    # The stop on the exchange closes the whole position, which is now the quota of the flow.
    resting = [each.order for orders in platform.protection_exchange.resting.values() for each in orders]
    assert [(each.kind, each.closing_direction) for each in resting] == [(ProtectionKind.STOP_LOSS, held.direction)]
