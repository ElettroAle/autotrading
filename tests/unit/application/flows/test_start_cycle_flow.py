"""The start of a cycle: the orders at limit of its flow are concluded before anything else (R1.5.6, ADR
ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti).
"""

from dataclasses import replace
from decimal import Decimal
from typing import cast
from uuid import uuid4

import pytest

from autotrading.application.flows.errors import FlowNotFoundError
from autotrading.application.flows.read_cycle_flow import ReadCycleFlowUseCase
from autotrading.application.flows.read_round_trip_cost import ReadRoundTripCostUseCase
from autotrading.application.flows.refresh_flow_universe import RefreshFlowUniverseUseCase, UniversePorts
from autotrading.application.flows.start_cycle_flow import StartCycleFlowUseCase
from autotrading.application.flows.universe_choice import UniverseMarkets
from autotrading.domain.flows.asset_universe import AssetUniverse
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.flow_account import FakeFlowAccountAdapter
from tests.fakes.flow_repository import FlowStore, InMemoryFlowRepositoryAdapter
from tests.fakes.flow_universe_repository import InMemoryFlowUniverseRepositoryAdapter
from tests.fakes.universe_exit_closing import FakeUniverseExitClosingAdapter
from tests.fakes.universe_markets import FakeUniverseMarketsAdapter
from tests.fakes.waiting_order_runs import FakeWaitingOrdersAdapter
from tests.support.account_reconciliations import Bench
from tests.support.activity import READ_AT
from tests.support.flows import a_configuration, a_flow

TENANT = TenantId.new()
ACCOUNT = uuid4()


class NeverReached:
    """What a cycle that stops at its reconciliation never asks."""

    def execute(self, *_: object) -> object:
        raise AssertionError


def refresh_on(store: FlowStore, markets: FakeUniverseMarketsAdapter | None = None) -> RefreshFlowUniverseUseCase:
    accounts = FakeFlowAccountAdapter()
    accounts.add(ACCOUNT, Decimal(1000))
    return RefreshFlowUniverseUseCase(
        InMemoryFlowRepositoryAdapter(store, TENANT),
        UniversePorts(
            InMemoryFlowUniverseRepositoryAdapter(store, TENANT),
            UniverseMarkets(accounts, {"Hyperliquid": markets or FakeUniverseMarketsAdapter()}),
            FakeUniverseExitClosingAdapter(),
        ),
    )


def test_the_waiting_orders_of_the_flow_are_concluded_before_its_account_is_reconciled() -> None:
    bench, waiting, flow_id = Bench(), FakeWaitingOrdersAdapter(run="concludi"), uuid4()
    start = StartCycleFlowUseCase(
        waiting,
        bench.for_cycle,
        cast("ReadCycleFlowUseCase", NeverReached()),
        cast("ReadRoundTripCostUseCase", NeverReached()),
        refresh_on(FlowStore()),
    )

    # The universe is the first to look for the flow: what was asked before it came before it.
    with pytest.raises(FlowNotFoundError):
        start.execute(flow_id, READ_AT, READ_AT)

    assert waiting.asked == [("concludi", flow_id, None)]
    assert bench.activity.read == []


def test_the_universe_of_the_flow_is_chosen_before_its_account_is_reconciled() -> None:
    # R7.2.4: the cycle trades the assets of the universe, so the account is read after it.
    store, markets = FlowStore(), FakeUniverseMarketsAdapter()
    configuration = replace(a_configuration(), assets=(), asset_universe=AssetUniverse(size=1))
    flow = a_flow(TENANT, status=FlowStatus.ACTIVE, account_id=ACCOUNT, configuration=configuration)
    store.flows.append(flow)
    markets.trade("BTC", Decimal(1))
    bench = Bench()
    start = StartCycleFlowUseCase(
        FakeWaitingOrdersAdapter(run="concludi"),
        bench.for_cycle,
        cast("ReadCycleFlowUseCase", NeverReached()),
        cast("ReadRoundTripCostUseCase", NeverReached()),
        refresh_on(store, markets),
    )

    with pytest.raises(FlowNotFoundError):
        start.execute(flow.id.value, READ_AT, READ_AT)

    assert store.universes[flow.id][0].assets == ("BTC",)
    assert bench.activity.read == []
