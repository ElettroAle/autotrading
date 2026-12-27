"""R7.2.4: the automatic universe of a flow as the user consults it."""

from dataclasses import replace
from datetime import UTC, datetime

from autotrading.application.flows.read_flow_universe import ReadFlowUniverseCommand, ReadFlowUniverseUseCase
from autotrading.domain.flows.asset_universe import AssetUniverse, FlowUniverse, UniverseUpdate
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.flow_repository import FlowStore, InMemoryFlowRepositoryAdapter
from tests.fakes.flow_universe_repository import InMemoryFlowUniverseRepositoryAdapter
from tests.support.flows import a_configuration, a_flow

TENANT = TenantId.new()
UPDATE = UniverseUpdate(datetime(2025, 12, 15, tzinfo=UTC), ("BTC", "SUI"), ("SUI",), ("ARB",))


def use_case_on(store: FlowStore) -> ReadFlowUniverseUseCase:
    return ReadFlowUniverseUseCase(
        InMemoryFlowRepositoryAdapter(store, TENANT), InMemoryFlowUniverseRepositoryAdapter(store, TENANT)
    )


def test_a_flow_with_the_list_has_no_universe() -> None:
    store = FlowStore()
    flow = a_flow(TENANT)
    store.flows.append(flow)

    assert use_case_on(store).execute(ReadFlowUniverseCommand(flow.id)) is None


def test_the_universe_of_a_flow_has_its_latest_update_and_the_next() -> None:
    store = FlowStore()
    flow = a_flow(TENANT, configuration=replace(a_configuration(), asset_universe=AssetUniverse()))
    store.flows.append(flow)
    InMemoryFlowUniverseRepositoryAdapter(store, TENANT).add(flow, UPDATE)

    universe = use_case_on(store).execute(ReadFlowUniverseCommand(flow.id))

    assert universe == FlowUniverse(AssetUniverse(), UPDATE)
    assert universe.next_update == datetime(2025, 12, 22, tzinfo=UTC)


def test_before_the_first_cycle_the_universe_has_no_update() -> None:
    store = FlowStore()
    flow = a_flow(TENANT, configuration=replace(a_configuration(), asset_universe=AssetUniverse(size=5)))
    store.flows.append(flow)

    universe = use_case_on(store).execute(ReadFlowUniverseCommand(flow.id))

    assert universe == FlowUniverse(AssetUniverse(size=5), None)
    assert universe.next_update is None
