"""The quotas of an asset and the assets with quotas, for the protections of the quotas (R1.1.10, ADR
stop-delle-quote-sull-exchange-e-sorvegliati)."""

from decimal import Decimal
from uuid import uuid4

from autotrading.application.flows.list_shared_assets import ListSharedAssetsUseCase
from autotrading.application.flows.read_asset_quotas import ReadAssetQuotasUseCase
from autotrading.application.flows.record_account_executions import RecordAccountExecutionsUseCase
from autotrading.domain.flows.asset_quota import AssetQuota, HeldQuota, SharedAsset
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.account_activity import FakeAccountActivityAdapter
from tests.fakes.flow_ledger import InMemoryFlowLedgerAdapter
from tests.fakes.flow_repository import FlowStore, InMemoryFlowRepositoryAdapter
from tests.fakes.platform_orders import InMemoryPlatformOrdersAdapter
from tests.support.activity import an_activity
from tests.support.flows import a_configuration, a_flow

TENANT = TenantId(uuid4())
ACCOUNT = uuid4()


def flows_on_sol(count: int) -> FlowStore:
    store = FlowStore()
    for number in range(count):
        configuration = a_configuration(assets=("SOL",))
        store.flows.append(a_flow(TENANT, account_id=ACCOUNT, configuration=configuration, name=f"f{number}"))
    return store


def quotas_use_case(store: FlowStore, ledger: InMemoryFlowLedgerAdapter) -> ReadAssetQuotasUseCase:
    flows, activity = InMemoryFlowRepositoryAdapter(store, TENANT), FakeAccountActivityAdapter()
    activity.activities[ACCOUNT] = an_activity()
    recording = RecordAccountExecutionsUseCase(flows, activity, InMemoryPlatformOrdersAdapter(), ledger, activity)
    return ReadAssetQuotasUseCase(flows, recording, ledger)


def test_an_asset_a_flow_has_alone_has_no_quotas() -> None:
    assert quotas_use_case(flows_on_sol(1), InMemoryFlowLedgerAdapter()).execute(ACCOUNT, "SOL") is None


def test_the_quotas_of_a_shared_asset_are_given_with_their_flow_size_entry_and_leverage() -> None:
    store, ledger = flows_on_sol(2), InMemoryFlowLedgerAdapter()
    alfa = store.flows[0]
    ledger.quotas[ACCOUNT] = (AssetQuota(alfa.id, "SOL", Decimal(-4), Decimal(110), 3, Decimal(100)),)

    quotas = quotas_use_case(store, ledger).execute(ACCOUNT, "SOL")

    assert quotas == (HeldQuota(alfa.id.value, Decimal(-4), Decimal(110), 3),)


def test_the_assets_with_quotas_are_listed_by_account() -> None:
    store, ledger = flows_on_sol(2), InMemoryFlowLedgerAdapter()
    ledger.quotas[ACCOUNT] = tuple(
        AssetQuota(flow.id, asset, Decimal(1), Decimal(1), 1, Decimal(1))
        for asset in ("SOL", "BTC")
        for flow in store.flows
    )
    flows = InMemoryFlowRepositoryAdapter(store, TENANT)

    assets = ListSharedAssetsUseCase(flows, ledger).execute()

    assert assets == (SharedAsset(ACCOUNT, "BTC"), SharedAsset(ACCOUNT, "SOL"))
