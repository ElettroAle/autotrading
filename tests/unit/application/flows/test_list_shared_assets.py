from decimal import Decimal
from uuid import UUID, uuid4

from autotrading.application.flows.list_shared_assets import ListSharedAssetsUseCase
from autotrading.domain.flows.asset_quota import AssetQuota, SharedAsset
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.flow_ledger import InMemoryFlowLedgerAdapter
from tests.fakes.flow_repository import FlowStore, InMemoryFlowRepositoryAdapter
from tests.support.flows import a_flow

TENANT = TenantId(uuid4())


class Bench:
    def __init__(self) -> None:
        self.store = FlowStore()
        self.ledger = InMemoryFlowLedgerAdapter()
        self.use_case = ListSharedAssetsUseCase(InMemoryFlowRepositoryAdapter(self.store, TENANT), self.ledger)

    def flow(self, account_id: UUID) -> Flow:
        flow = a_flow(TENANT, account_id=account_id, status=FlowStatus.ACTIVE)
        self.store.flows.append(flow)
        return flow

    def hold(self, flow: Flow, *assets: str) -> None:
        account_id = flow.assigned_account_id
        quotas = tuple(AssetQuota(flow.id, asset, Decimal(1), Decimal(100), 1) for asset in assets)
        self.ledger.quotas[account_id] = self.ledger.quotas_of(account_id) + quotas


def test_each_asset_with_quotas_is_listed_once_for_its_account_in_order() -> None:
    bench = Bench()
    first, second = uuid4(), uuid4()
    alfa, beta, gamma = bench.flow(first), bench.flow(first), bench.flow(second)
    bench.hold(alfa, "SOL", "BTC")
    bench.hold(beta, "SOL")
    bench.hold(gamma, "ETH")

    assert bench.use_case.execute() == (
        SharedAsset(first, "BTC"),
        SharedAsset(first, "SOL"),
        SharedAsset(second, "ETH"),
    )


def test_accounts_without_quotas_have_nothing_to_watch() -> None:
    bench = Bench()
    bench.flow(uuid4())

    assert bench.use_case.execute() == ()


def test_without_flows_nothing_is_watched() -> None:
    assert Bench().use_case.execute() == ()
