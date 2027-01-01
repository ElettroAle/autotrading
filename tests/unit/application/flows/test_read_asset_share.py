"""The share of a flow on an asset, read before an order of the flow is sent (R1.1.10, ADR
aperture-e-chiusure-di-un-flusso-sulla-sua-quota)."""

from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from autotrading.application.flows.read_asset_share import ReadAssetShareUseCase
from autotrading.application.flows.record_account_executions import RecordAccountExecutionsUseCase
from autotrading.domain.flows.asset_quota import AssetQuota, AssetShare
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.ledger import Execution
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.account_activity import FakeAccountActivityAdapter
from tests.fakes.flow_ledger import InMemoryFlowLedgerAdapter
from tests.fakes.flow_repository import FlowStore, InMemoryFlowRepositoryAdapter
from tests.fakes.platform_orders import InMemoryPlatformOrdersAdapter
from tests.support.activity import a_position, an_activity
from tests.support.flows import a_configuration, a_flow

TENANT = TenantId(uuid4())
ACCOUNT = uuid4()


class Bench:
    """An account whose flow alfa holds a long of 10 SOL it opened alone, not recorded in the ledger yet."""

    def __init__(self) -> None:
        self.store = FlowStore()
        self.alfa = self.flow("SOL")
        self.activity, orders = FakeAccountActivityAdapter(), InMemoryPlatformOrdersAdapter()
        activity = self.activity
        order_id = uuid4()
        orders.add(order_id, ACCOUNT, self.alfa.id, leverage=1)
        activity.activities[ACCOUNT] = an_activity(
            positions=(a_position("SOL", size=Decimal(10), entry_price=Decimal(100), mark_price=Decimal(100)),)
        )
        activity.executions[ACCOUNT] = [
            Execution(
                "1",
                "1",
                order_id,
                "SOL",
                Decimal(10),
                Decimal(100),
                Decimal(0),
                Decimal(0),
                Decimal(0),
                liquidation=False,
                executed_at=datetime(2026, 11, 10, 11, 0, tzinfo=UTC),
            )
        ]
        flows = InMemoryFlowRepositoryAdapter(self.store, TENANT)
        self.ledger = InMemoryFlowLedgerAdapter()
        recording = RecordAccountExecutionsUseCase(flows, activity, orders, self.ledger, activity)
        self.use_case = ReadAssetShareUseCase(flows, recording, self.ledger)

    def flow(self, asset: str) -> Flow:
        configuration = a_configuration(assets=(asset,))
        flow = a_flow(TENANT, account_id=ACCOUNT, configuration=configuration, name=f"f{len(self.store.flows)}")
        self.store.flows.append(flow)
        return flow

    def share(self, flow: Flow) -> AssetShare | None:
        return self.use_case.execute(ACCOUNT, flow.id.value, "SOL")


def test_an_asset_a_flow_has_alone_has_no_share_and_records_nothing() -> None:
    bench = Bench()

    assert bench.share(bench.alfa) is None
    assert bench.ledger.entries_of(bench.alfa.id) == []


def test_before_the_order_of_a_second_flow_the_open_position_becomes_the_quota_of_the_first() -> None:
    bench = Bench()
    beta = bench.flow("SOL")

    assert bench.share(beta) is not None
    assert [(quota.flow_id, quota.size) for quota in bench.ledger.quotas_of(ACCOUNT)] == [
        (FlowId(bench.alfa.id.value), Decimal(10))
    ]
    assert (bench.share(beta).size, bench.share(bench.alfa).size) == (Decimal(0), Decimal(10))  # type: ignore[union-attr]  # shared: asserted above


def test_an_asset_the_last_executions_leave_to_one_flow_has_no_share() -> None:
    # Alfa keeps the asset shared with its open quota alone: its closing, not recorded yet, ends the sharing.
    bench = Bench()
    alfa = bench.store.flows[0] = replace(bench.alfa, configuration=a_configuration(assets=("BTC",)))
    beta = bench.flow("SOL")
    bench.ledger.quotas[ACCOUNT] = (AssetQuota(alfa.id, "SOL", Decimal(10), Decimal(100), 1, Decimal(100)),)
    (opening,) = bench.activity.executions[ACCOUNT]
    bench.activity.executions[ACCOUNT] = [replace(opening, size=Decimal(-10), start_position=Decimal(10))]

    assert bench.share(beta) is None
    assert bench.ledger.quotas_of(ACCOUNT) == ()
