"""R7.2.4: the list of today of an automatic universe, also before the flow exists (ADR
universo-automatico-degli-asset-per-volume)."""

from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from autotrading.application.flows.errors import FlowAccountNotFoundError
from autotrading.application.flows.preview_asset_universe import (
    PreviewAssetUniverseCommand,
    PreviewAssetUniverseUseCase,
)
from autotrading.application.flows.universe_choice import UniverseMarkets
from autotrading.domain.flows.asset_universe import UniverseEntry
from autotrading.domain.flows.errors import UniverseSizeOutOfRangeError
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.cycles import FakeClockAdapter
from tests.fakes.flow_account import FakeFlowAccountAdapter
from tests.fakes.flow_repository import FlowStore, InMemoryFlowRepositoryAdapter
from tests.fakes.universe_markets import FakeUniverseMarketsAdapter
from tests.support.flows import a_configuration, a_flow

TENANT = TenantId.new()
ACCOUNT = uuid4()


@pytest.fixture
def world() -> tuple[FlowStore, FakeUniverseMarketsAdapter, PreviewAssetUniverseUseCase]:
    store, accounts, markets = FlowStore(), FakeFlowAccountAdapter(), FakeUniverseMarketsAdapter()
    accounts.add(ACCOUNT, Decimal(1000))
    use_case = PreviewAssetUniverseUseCase(
        InMemoryFlowRepositoryAdapter(store, TENANT),
        UniverseMarkets(accounts, {"Hyperliquid": markets}),
        FakeClockAdapter(datetime(2025, 12, 22, 10, tzinfo=UTC)).now,
    )
    return store, markets, use_case


def test_lists_the_assets_of_today_with_place_volume_and_age(
    world: tuple[FlowStore, FakeUniverseMarketsAdapter, PreviewAssetUniverseUseCase],
) -> None:
    _, markets, use_case = world
    markets.trade("BTC", Decimal(10), age_days=400)
    markets.trade("ETH", Decimal(5), age_days=120)

    entries = use_case.execute(PreviewAssetUniverseCommand(ACCOUNT, size=2, volume_days=7, minimum_age_days=90))

    assert entries == (UniverseEntry(1, "BTC", Decimal(70), 366), UniverseEntry(2, "ETH", Decimal(35), 120))


def test_the_parameters_not_given_take_their_defaults(
    world: tuple[FlowStore, FakeUniverseMarketsAdapter, PreviewAssetUniverseUseCase],
) -> None:
    _, markets, use_case = world
    for number in range(40):
        markets.trade(f"A{number:02d}", Decimal(number + 1), age_days=400)
    markets.trade("NUOVO", Decimal(1000), age_days=40)

    entries = use_case.execute(PreviewAssetUniverseCommand(ACCOUNT))

    assert len(entries) == 34
    assert "NUOVO" not in {entry.asset for entry in entries}


def test_the_flow_being_modified_keeps_its_own_assets_in_the_list(
    world: tuple[FlowStore, FakeUniverseMarketsAdapter, PreviewAssetUniverseUseCase],
) -> None:
    store, markets, use_case = world
    flow = a_flow(
        TENANT, status=FlowStatus.ACTIVE, account_id=ACCOUNT, configuration=replace(a_configuration(), assets=("SOL",))
    )
    store.flows.append(flow)
    markets.trade("SOL", Decimal(10))

    assert use_case.execute(PreviewAssetUniverseCommand(ACCOUNT, size=1)) == ()
    assert [
        entry.asset for entry in use_case.execute(PreviewAssetUniverseCommand(ACCOUNT, size=1, flow_id=flow.id))
    ] == ["SOL"]


def test_refuses_a_parameter_out_of_its_range(
    world: tuple[FlowStore, FakeUniverseMarketsAdapter, PreviewAssetUniverseUseCase],
) -> None:
    with pytest.raises(UniverseSizeOutOfRangeError):
        world[2].execute(PreviewAssetUniverseCommand(ACCOUNT, size=150))


def test_an_unknown_account_is_not_found(
    world: tuple[FlowStore, FakeUniverseMarketsAdapter, PreviewAssetUniverseUseCase],
) -> None:
    with pytest.raises(FlowAccountNotFoundError):
        world[2].execute(PreviewAssetUniverseCommand(uuid4()))
