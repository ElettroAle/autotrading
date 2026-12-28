"""R7.2.4: the automatic universe of a flow chosen again in its first cycle and in the first from each Monday at 00:00
UTC, the assets that left it closed in the same cycle, the previous universe kept when the market data fail (ADR
universo-automatico-degli-asset-per-volume)."""

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from autotrading.application.flows.errors import UniverseNotUpdatedError
from autotrading.application.flows.ports import UniverseExits
from autotrading.application.flows.refresh_flow_universe import (
    RefreshFlowUniverseCommand,
    RefreshFlowUniverseUseCase,
    UniversePorts,
)
from autotrading.application.flows.universe_choice import UniverseMarkets
from autotrading.domain.flows.asset_universe import HISTORY_DAYS, AssetUniverse, UniverseRefresh, UniverseUpdate
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.flow_account import FakeFlowAccountAdapter
from tests.fakes.flow_repository import FlowStore, InMemoryFlowRepositoryAdapter
from tests.fakes.flow_universe_repository import InMemoryFlowUniverseRepositoryAdapter
from tests.fakes.universe_exit_closing import FakeUniverseExitClosingAdapter
from tests.fakes.universe_markets import FakeUniverseMarketsAdapter
from tests.support.flows import a_configuration, a_flow

TENANT = TenantId.new()
ACCOUNT = uuid4()
MONDAY = datetime(2025, 12, 22, tzinfo=UTC)
TUESDAY = datetime(2025, 12, 23, tzinfo=UTC)
PREVIOUS_MONDAY = datetime(2025, 12, 15, tzinfo=UTC)


class Bench:
    def __init__(self) -> None:
        self.store = FlowStore()
        self.accounts = FakeFlowAccountAdapter()
        self.accounts.add(ACCOUNT, Decimal(1000))
        self.markets = FakeUniverseMarketsAdapter()
        self.closing = FakeUniverseExitClosingAdapter()
        self.universes = InMemoryFlowUniverseRepositoryAdapter(self.store, TENANT)
        self.use_case = RefreshFlowUniverseUseCase(
            InMemoryFlowRepositoryAdapter(self.store, TENANT),
            UniversePorts(self.universes, UniverseMarkets(self.accounts, {"Hyperliquid": self.markets}), self.closing),
        )

    def flow(
        self,
        name: str,
        universe: AssetUniverse | None,
        assets: tuple[str, ...] = (),
        status: FlowStatus = FlowStatus.ACTIVE,
    ) -> Flow:
        configuration = replace(a_configuration(), assets=assets, asset_universe=universe)
        flow = a_flow(TENANT, name=name, status=status, account_id=ACCOUNT, configuration=configuration)
        self.store.flows.append(flow)
        return flow

    def refresh(self, flow: Flow, at: datetime = MONDAY) -> UniverseRefresh | None:
        return self.use_case.execute(RefreshFlowUniverseCommand(flow.id, at))

    def assets_of(self, flow: Flow) -> tuple[str, ...]:
        return InMemoryFlowRepositoryAdapter(self.store, TENANT).get(flow.id).configuration.assets


@pytest.fixture
def bench() -> Bench:
    return Bench()


def test_a_flow_with_the_list_has_no_universe_to_refresh(bench: Bench) -> None:
    flow = bench.flow("alfa", None, ("BTC",))
    bench.markets.trade("ETH", Decimal(10))

    assert bench.refresh(flow) is None
    assert bench.markets.asked == []


def test_the_first_cycle_chooses_the_universe_and_saves_it(bench: Bench) -> None:
    flow = bench.flow("beta", AssetUniverse(size=2))
    for asset, value in (("BTC", 300), ("ETH", 200), ("SOL", 100)):
        bench.markets.trade(asset, Decimal(value))

    refresh = bench.refresh(flow)

    assert refresh == UniverseRefresh(UniverseUpdate(MONDAY, ("BTC", "ETH"), ("BTC", "ETH"), ()))
    assert bench.markets.asked == [(HISTORY_DAYS, date(2025, 12, 22))]
    assert bench.assets_of(flow) == ("BTC", "ETH")
    assert bench.closing.exits == []


def test_the_universe_leaves_out_the_assets_of_another_flow_of_the_account(bench: Bench) -> None:
    bench.flow("gamma", None, ("SOL",))
    flow = bench.flow("beta", AssetUniverse(size=2))
    for asset, value in (("SOL", 300), ("BTC", 200), ("ETH", 100)):
        bench.markets.trade(asset, Decimal(value))

    bench.refresh(flow)

    assert bench.assets_of(flow) == ("BTC", "ETH")


def test_a_cycle_before_the_next_monday_leaves_the_universe_as_it_is(bench: Bench) -> None:
    flow = bench.flow("beta", AssetUniverse(size=1))
    bench.markets.trade("BTC", Decimal(1))
    bench.refresh(flow, MONDAY)

    assert bench.refresh(flow, TUESDAY) is None
    assert len(bench.markets.asked) == 1


def test_the_first_cycle_from_monday_closes_the_assets_that_left(bench: Bench) -> None:
    flow = bench.flow("beta", AssetUniverse(size=2))
    bench.universes.add(flow, UniverseUpdate(PREVIOUS_MONDAY, ("BTC", "ARB"), ("BTC", "ARB"), ()))
    for asset, value in (("BTC", 300), ("SUI", 200), ("ARB", 100)):
        bench.markets.trade(asset, Decimal(value))

    refresh = bench.refresh(flow)

    assert refresh is not None
    assert refresh.update == UniverseUpdate(MONDAY, ("BTC", "SUI"), ("SUI",), ("ARB",))
    assert bench.closing.exits == [UniverseExits(ACCOUNT, flow.id.value, "beta", MONDAY, ("ARB",))]
    assert bench.assets_of(flow) == ("BTC", "SUI")


def test_failed_market_data_keep_the_previous_universe_and_say_why(bench: Bench) -> None:
    flow = bench.flow("beta", AssetUniverse(size=2))
    bench.universes.add(flow, UniverseUpdate(PREVIOUS_MONDAY, ("BTC", "ARB"), ("BTC", "ARB"), ()))
    bench.markets.unavailable = True

    refresh = bench.refresh(flow)

    assert refresh == UniverseRefresh.failed("volumi non disponibili")
    assert refresh.note == "universo non aggiornato: volumi non disponibili"
    assert bench.assets_of(flow) == ("BTC", "ARB")
    assert bench.universes.latest(flow.id) == UniverseUpdate(PREVIOUS_MONDAY, ("BTC", "ARB"), ("BTC", "ARB"), ())


def test_failed_market_data_without_a_previous_universe_stop_the_cycle(bench: Bench) -> None:
    flow = bench.flow("beta", AssetUniverse())
    bench.markets.unavailable = True

    with pytest.raises(UniverseNotUpdatedError, match="universo non aggiornato: volumi non disponibili"):
        bench.refresh(flow)


def test_the_list_given_before_the_universe_is_the_previous_one(bench: Bench) -> None:
    flow = bench.flow("beta", AssetUniverse(size=1), ("ARB",))
    bench.markets.trade("BTC", Decimal(1))

    refresh = bench.refresh(flow)

    assert refresh is not None
    assert refresh.update == UniverseUpdate(MONDAY, ("BTC",), ("BTC",), ("ARB",))


def test_an_exchange_without_market_data_is_a_failure_of_the_market_data(bench: Bench) -> None:
    flow = bench.flow("beta", AssetUniverse(size=1), ("ARB",))
    bench.accounts.exchanges[ACCOUNT] = "Altro"

    refresh = bench.refresh(flow)

    assert refresh == UniverseRefresh.failed("volumi non disponibili")
