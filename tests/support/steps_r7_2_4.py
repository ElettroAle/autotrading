"""R7.2.4: a flow may choose its assets by itself, the first by volume, and choose them again every week; run as the
worker, the API and the MCP server compose them (ADR universo-automatico-degli-asset-per-volume).

The account "sim" of the scenarios is an account of the exchange of the cycles: the cycles of the tests run on it, and
the universe of a simulated account is read on the market data of the real exchange all the same.
"""

from dataclasses import dataclass, replace
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from pytest_bdd import given, then, when

from autotrading.application.flows.create_flow import AssetUniverseRequest
from autotrading.application.flows.modify_flow import ModifyFlowCommand
from autotrading.domain.errors import AutotradingError
from autotrading.domain.flows.asset_universe import AssetUniverse, UniverseUpdate
from autotrading.domain.flows.closed_position import CloseReason
from autotrading.domain.flows.cycle_interval import CycleInterval
from autotrading.domain.flows.cycle_start_time import CycleStartTime
from autotrading.domain.flows.cycle_step import CycleStep
from autotrading.domain.flows.flow import Flow
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.execution import Execution
from autotrading.domain.orders.flow_link import FlowLink
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.order import Order, OrderOrigin, OrderRequest, OrderSource
from autotrading.domain.orders.slippage import Slippage
from tests.fakes.flow_universe_repository import InMemoryFlowUniverseRepositoryAdapter
from tests.fakes.universe_markets import FakeUniverseMarketsAdapter
from tests.support.flow_cycles import FlowCycles
from tests.support.lifecycle_steps import hold_position
from tests.support.mcp_session import McpSession, body_of
from tests.support.steps import quoted
from tests.support.steps_r3_1_2 import NO_DECISIONS

USER = "anna"
FLOW = "beta"
# 15/12 and 22/12 are Mondays in 2025: the scenarios speak of that December.
YEAR = 2025
PREVIOUS_MONDAY = datetime(YEAR, 12, 15, tzinfo=UTC)
UPDATE_MONDAY = datetime(YEAR, 12, 22, tzinfo=UTC)
# The assets of the market of the scenarios, from the largest volume down: A01 first.
MARKET_ASSETS = 50
TOP_VOLUME = 10_000


def asset_of(place: int) -> str:
    return f"A{place:02d}"


@dataclass
class UniverseSteps:
    """The account of the user, the flows on it, the market data of the universe and what the user read."""

    flow_cycles: FlowCycles
    account: str = ""
    refusal: AutotradingError | None = None
    read: dict[str, object] | None = None
    previous: UniverseUpdate | None = None

    @property
    def markets(self) -> FakeUniverseMarketsAdapter:
        return self.flow_cycles.universe_markets

    def market_of_assets(self, count: int = MARKET_ASSETS, age_days: int = 1000) -> None:
        for place in range(1, count + 1):
            self.markets.trade(asset_of(place), Decimal(TOP_VOLUME - place), age_days)

    def ensure_market(self) -> None:
        if not self.markets.assets:
            self.market_of_assets()

    def ensure_flow(self, universe: AssetUniverse | None = None) -> Flow:
        """Beta on the universe, active on the account of the user, added once; a universe given replaces its own."""
        if FLOW not in self.flow_cycles.users:
            self.flow_cycles.add_flow(USER, FLOW, account=self.account)
            self.flow_cycles.model.text = NO_DECISIONS
            universe = universe or AssetUniverse()
        if universe is not None:
            self.flow_cycles.reconfigure(FLOW, lambda each: replace(each, assets=(), asset_universe=universe))
        return self.flow_cycles.flow(FLOW)

    def updates(self) -> list[UniverseUpdate]:
        return self.flow_cycles.platform.flows.universes.get(self.ensure_flow(None).id, [])

    def universe(self) -> tuple[str, ...]:
        return self.updates()[-1].assets

    def updated_before(self, assets: tuple[str, ...], at: datetime = PREVIOUS_MONDAY) -> None:
        """An update of the universe of beta before the cycles of the scenario."""
        flow = self.ensure_flow()
        self.previous = UniverseUpdate(at, assets, assets, ())
        InMemoryFlowUniverseRepositoryAdapter(self.flow_cycles.platform.flows, flow.tenant_id).add(flow, self.previous)

    def run_at(self, instant: datetime) -> None:
        """The cycle of beta at the instant: a flow anchored after it is anchored there, on the grid of its cycles."""
        flow = self.ensure_flow(None)
        flows = self.flow_cycles.platform.flows
        flows.anchors[flow.id] = min(flows.anchors.get(flow.id, instant), instant)
        flows.first_starts[flow.id] = min(flows.first_starts.get(flow.id, instant), instant)
        self.flow_cycles.clock.current = instant
        self.flow_cycles.plan_round(only=FLOW)

    def first_update(self) -> None:
        self.ensure_market()
        self.ensure_flow()
        self.run_at(UPDATE_MONDAY)

    def opened_by_the_flow(self, asset: str, size: Decimal) -> None:
        """The order of a cycle of beta that opened the position, which its closing is recorded against."""
        flow = self.ensure_flow(None)
        link = FlowLink(flow.id.value, PREVIOUS_MONDAY, asset)
        market_order = MarketOrder.opening(asset, Direction.LONG, size, Slippage.default())
        request = OrderRequest(flow.assigned_account_id, OrderSource(OrderOrigin.FLOW, flow=link), 1, market_order)
        execution = Execution(size, Decimal(1), Decimal("0.01"), Decimal(0), PREVIOUS_MONDAY)
        self.flow_cycles.platform.orders_of(flow.tenant_id).add(Order.executed(request, execution))

    def mcp(self) -> McpSession:
        return McpSession(self.flow_cycles.platform)


@pytest.fixture(name="flow_cycles")
def flow_cycles_of_the_universe() -> FlowCycles:
    return FlowCycles()


@pytest.fixture
def universes(flow_cycles: FlowCycles) -> UniverseSteps:
    return UniverseSteps(flow_cycles)


# Given


@given(quoted('che "{user}" ha il conto simulato "{account}"'))
def simulated_account(universes: UniverseSteps, user: str, account: str) -> None:
    assert user == USER
    universes.account = account
    universes.flow_cycles.account_of(user, account)


@given(quoted('che sul conto "{account}" sono negoziabili {count} asset quotati da più di {days} giorni'))
def tradable_assets(universes: UniverseSteps, account: str, count: str, days: str) -> None:
    assert account == universes.account
    universes.market_of_assets(int(count), int(days) + 1)


@given(quoted('che l\'asset "{asset}" è quotato da {days} giorni ed è il primo per volume'))
def young_asset(universes: UniverseSteps, asset: str, days: str) -> None:
    universes.ensure_market()
    universes.markets.trade(asset, Decimal(TOP_VOLUME * 2), int(days))


@given(quoted('che l\'asset "{asset}" è fra i primi per volume ma non è negoziabile sul conto "{account}"'))
def untradable_asset(universes: UniverseSteps, asset: str, account: str) -> None:
    assert account == universes.account
    universes.ensure_market()
    universes.markets.trade(asset, Decimal(TOP_VOLUME * 2))
    universes.markets.untradable.add(asset)


@given(quoted('che il flusso "{flow}" sul conto "{account}" ha l\'asset "{asset}"'))
def other_flow(universes: UniverseSteps, flow: str, account: str, asset: str) -> None:
    universes.ensure_market()
    universes.markets.trade(asset, Decimal(TOP_VOLUME * 2))
    universes.flow_cycles.add_flow(USER, flow, assets=(asset,), account=account)


@given(quoted('che "{flow}" ha il ciclo ogni 24 ore alle 00:00 UTC'))
def daily_cycle(universes: UniverseSteps, flow: str) -> None:
    assert flow == FLOW
    universes.ensure_market()
    universes.ensure_flow()
    universes.flow_cycles.reconfigure(
        FLOW, lambda each: replace(each, cycle_interval=CycleInterval(1440), cycle_start_time=CycleStartTime(0, 0))
    )
    universes.updated_before(tuple(asset_of(place) for place in range(2, 36)))


@given(quoted('che "{flow}" ha un long aperto su "{asset}"'))
def open_long(universes: UniverseSteps, flow: str, asset: str) -> None:
    assert flow == FLOW
    universes.ensure_market()
    platform = universes.flow_cycles.platform
    platform.order_exchange.markets[asset] = Market(
        asset, max_leverage=10, size_decimals=1, mid_price=Decimal(1), min_order_value=Decimal(10)
    )
    universes.updated_before((*(asset_of(place) for place in range(1, 34)), asset))
    hold_position(platform, USER, universes.account, asset, Decimal(20))
    universes.opened_by_the_flow(asset, Decimal(20))


@given(quoted("che \"{asset}\" esce dall'universo all'aggiornamento"))
def asset_leaves(universes: UniverseSteps, asset: str) -> None:
    universes.markets.trade(asset, Decimal(1))


@given(quoted("che i volumi non sono disponibili all'aggiornamento"))
def volumes_unavailable(universes: UniverseSteps) -> None:
    universes.ensure_market()
    universes.updated_before(tuple(asset_of(place) for place in range(1, 35)))
    universes.markets.unavailable = True


@given(quoted('che l\'universo di "{flow}" si è aggiornato lunedì 15/12 con "{entered}" entrato e "{exited}" uscito'))
def updated_on_monday(universes: UniverseSteps, flow: str, entered: str, exited: str) -> None:
    assert flow == FLOW
    flow_of = universes.ensure_flow()
    assets = (*(asset_of(place) for place in range(1, 34)), entered)
    update = UniverseUpdate(PREVIOUS_MONDAY, assets, (entered,), (exited,))
    InMemoryFlowUniverseRepositoryAdapter(universes.flow_cycles.platform.flows, flow_of.tenant_id).add(flow_of, update)


# When


@when(quoted('"{user}" crea il flusso "{flow}" con universo automatico di {size} asset su {days} giorni'))
def flow_with_universe(universes: UniverseSteps, user: str, flow: str, size: str, days: str) -> None:
    assert (user, flow) == (USER, FLOW)
    universes.ensure_flow(AssetUniverse(int(size), int(days)))


@when(quoted('"{flow}" esegue il primo ciclo'))
def first_cycle(universes: UniverseSteps, flow: str) -> None:
    assert flow == FLOW
    universes.run_at(UPDATE_MONDAY)


@when(quoted('l\'universo di "{flow}" con età minima {days} si aggiorna'))
def update_with_age(universes: UniverseSteps, flow: str, days: str) -> None:
    assert flow == FLOW
    universes.ensure_flow(AssetUniverse(minimum_age_days=int(days)))
    universes.first_update()


@when(quoted('l\'universo di "{flow}" si aggiorna'))
def universe_updates(universes: UniverseSteps, flow: str) -> None:
    assert flow == FLOW
    universes.first_update()


@when(quoted('"{flow}" esegue il ciclo di lunedì 22/12 alle 00:00'))
def monday_cycle(universes: UniverseSteps, flow: str) -> None:
    assert flow == FLOW
    universes.run_at(UPDATE_MONDAY)


@when(quoted('"{flow}" esegue il ciclo dell\'aggiornamento'))
def update_cycle(universes: UniverseSteps, flow: str) -> None:
    assert flow == FLOW
    universes.run_at(UPDATE_MONDAY)


@when(quoted('"{user}" salva "{flow}" con universo automatico di {size} asset'))
def save_out_of_range(universes: UniverseSteps, user: str, flow: str, size: str) -> None:
    assert flow == FLOW
    beta = universes.ensure_flow()
    command = ModifyFlowCommand(beta.id, asset_universe=AssetUniverseRequest(active=True, size=int(size)))
    try:
        universes.flow_cycles.platform.use_cases_of(user).modify_flow.execute(command)
    except AutotradingError as error:
        universes.refusal = error


@when(quoted('"{user}" legge lo stato di "{flow}" con gli strumenti MCP'))
def read_with_mcp(universes: UniverseSteps, user: str, flow: str) -> None:
    assert flow == FLOW
    if not universes.updates():
        universes.first_update()
    result = universes.mcp().call_as(user, "read_flow_universe", {"flow_id": str(universes.ensure_flow(None).id.value)})
    assert not result.is_error, body_of(result)
    universes.read = body_of(result)


# Then


@then(quoted('l\'universo di "{flow}" sono i {size} asset col volume più alto degli ultimi {days} giorni chiusi'))
def first_by_volume(universes: UniverseSteps, flow: str, size: str, days: str) -> None:
    assert flow == FLOW
    assert universes.universe() == tuple(asset_of(place) for place in range(1, int(size) + 1))
    assert universes.markets.asked[-1][1] == UPDATE_MONDAY.date()
    assert universes.flow_cycles.flow(FLOW).configuration.asset_universe == AssetUniverse(int(size), int(days))


@then(quoted('"{asset}" non è nell\'universo'))
def not_in_universe(universes: UniverseSteps, asset: str) -> None:
    assert asset not in universes.universe()
    assert len(universes.universe()) == AssetUniverse().size


@then(quoted("\"{asset}\" non è nell'universo e al suo posto c'è il successivo per volume"))
def replaced_by_the_next(universes: UniverseSteps, asset: str) -> None:
    next_one = asset_of(AssetUniverse().size)
    assert asset not in universes.universe()
    assert universes.universe() == tuple(asset_of(place) for place in range(1, AssetUniverse().size + 1))
    assert next_one in universes.universe()


@then(quoted('"{asset}" non è nell\'universo di "{flow}" e al suo posto c\'è il successivo per volume'))
def other_flow_asset_replaced(universes: UniverseSteps, asset: str, flow: str) -> None:
    assert flow == FLOW
    replaced_by_the_next(universes, asset)


@then(quoted('l\'universo di "{flow}" si aggiorna'))
def updated_now(universes: UniverseSteps, flow: str) -> None:
    assert flow == FLOW
    assert universes.updates()[-1].updated_at == UPDATE_MONDAY
    assert universes.updates()[-1] != universes.previous


@then(quoted("il ciclo di martedì 23/12 non aggiorna l'universo"))
def tuesday_keeps(universes: UniverseSteps) -> None:
    count = len(universes.updates())
    universes.run_at(datetime(YEAR, 12, 23, tzinfo=UTC))
    assert universes.flow_cycles.last_record(FLOW).planned_at == datetime(YEAR, 12, 23, tzinfo=UTC)
    assert len(universes.updates()) == count
    assert universes.updates()[-1].updated_at == UPDATE_MONDAY


@then(quoted('"{flow}" chiude il long su "{asset}" con il motivo "{reason}"'))
def closed_for_the_exit(universes: UniverseSteps, flow: str, asset: str, reason: str) -> None:
    assert flow == FLOW
    platform = universes.flow_cycles.platform
    [closed] = [each for each in platform.closed_positions.positions if each.asset == asset]
    assert (closed.reason, closed.reason.value) == (CloseReason.UNIVERSE_EXIT, reason)
    assert asset not in {coin for _, coin in platform.order_exchange.positions}
    assert asset in universes.updates()[-1].exited


@then(quoted('l\'universo di "{flow}" resta quello precedente'))
def previous_kept(universes: UniverseSteps, flow: str) -> None:
    assert flow == FLOW
    assert universes.updates()[-1] == universes.previous
    assert universes.flow_cycles.flow(FLOW).configuration.assets == universes.universe()


@then(quoted('il ciclo registra "{note}"'))
def cycle_records(universes: UniverseSteps, note: str) -> None:
    record = universes.flow_cycles.last_record(FLOW)
    [state] = [document.content for document in record.documents if document.step is CycleStep.READ_FLOW_STATE]
    assert state["universo"] == {"nota": note}


@then(quoted('il salvataggio è rifiutato con motivo "{reason}"'))
def refused(universes: UniverseSteps, reason: str) -> None:
    assert universes.refusal is not None
    assert str(universes.refusal) == reason
    assert universes.flow_cycles.flow(FLOW).configuration.asset_universe == AssetUniverse()


@then("la risposta riporta la lista corrente, l'ultimo e il prossimo aggiornamento, gli entrati e gli usciti")
def mcp_answer(universes: UniverseSteps) -> None:
    update = universes.updates()[-1]
    assert universes.read is not None
    assert universes.read["assets"] == list(update.assets)
    assert (universes.read["updated_at"], universes.read["next_update"]) == (
        "2025-12-22T00:00:00Z",
        "2025-12-29T00:00:00Z",
    )
    assert (universes.read["entered"], universes.read["exited"]) == (list(update.entered), list(update.exited))
