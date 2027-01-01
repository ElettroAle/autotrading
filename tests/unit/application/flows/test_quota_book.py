from decimal import Decimal
from uuid import uuid4

from autotrading.application.flows.quota_book import read_quota_book
from autotrading.domain.flows.asset_quota import AssetQuota
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.flow_ledger import InMemoryFlowLedgerAdapter
from tests.support.activity import a_position, an_activity
from tests.support.flows import a_configuration, a_flow

TENANT = TenantId(uuid4())
ACCOUNT = uuid4()


def flow_on(*assets: str) -> Flow:
    configuration = a_configuration(assets=assets)
    return a_flow(TENANT, account_id=ACCOUNT, status=FlowStatus.ACTIVE, configuration=configuration)


def test_an_account_without_shared_assets_has_an_empty_book() -> None:
    ledger = InMemoryFlowLedgerAdapter()
    ledger.quotas[ACCOUNT] = (AssetQuota(FlowId.new(), "SOL", Decimal(1), Decimal(1), 1),)

    book = read_quota_book([flow_on("SOL"), flow_on("BTC")], ledger, ACCOUNT, an_activity())

    assert (book.shared, book.quotas) == (frozenset(), ())


def test_the_recorded_quotas_are_read_as_they_are() -> None:
    alfa, beta, ledger = flow_on("SOL"), flow_on("SOL"), InMemoryFlowLedgerAdapter()
    ledger.quotas[ACCOUNT] = (AssetQuota(alfa.id, "SOL", Decimal(2), Decimal(100), 1),)

    book = read_quota_book([alfa, beta], ledger, ACCOUNT, an_activity(positions=(a_position("SOL"),)))

    assert book.quotas == ledger.quotas[ACCOUNT]


def test_a_position_of_an_asset_just_shared_is_already_the_quota_of_its_flow() -> None:
    alfa, beta, ledger = flow_on("SOL"), flow_on("SOL"), InMemoryFlowLedgerAdapter()
    ledger.expect(alfa.id, "SOL", Decimal(1))

    book = read_quota_book([alfa, beta], ledger, ACCOUNT, an_activity(positions=(a_position("SOL"),)))

    assert [(quota.flow_id, quota.size) for quota in book.quotas] == [(alfa.id, Decimal(1))]
    assert ledger.quotas == {}


def test_a_quota_kept_by_a_flow_whose_asset_left_its_universe_is_still_read() -> None:
    alfa, beta, ledger = flow_on("BTC"), flow_on("SOL"), InMemoryFlowLedgerAdapter()
    ledger.quotas[ACCOUNT] = (AssetQuota(alfa.id, "SOL", Decimal(2), Decimal(100), 1),)

    book = read_quota_book([alfa, beta], ledger, ACCOUNT, an_activity())

    assert book.quotas == ledger.quotas[ACCOUNT]
