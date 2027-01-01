from decimal import Decimal
from uuid import uuid4

from autotrading.application.flows.read_shared_holdings import ReadSharedHoldingsUseCase
from autotrading.domain.accounts.position import Position, PositionSide
from autotrading.domain.flows.asset_quota import AssetQuota, FlowHolding, SharedHolding
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.flow_ledger import InMemoryFlowLedgerAdapter
from tests.fakes.flow_repository import FlowStore, InMemoryFlowRepositoryAdapter
from tests.support.flows import a_configuration, a_flow

TENANT = TenantId(uuid4())
ACCOUNT = uuid4()


class Bench:
    def __init__(self) -> None:
        self.store = FlowStore()
        self.ledger = InMemoryFlowLedgerAdapter()
        self.use_case = ReadSharedHoldingsUseCase(InMemoryFlowRepositoryAdapter(self.store, TENANT), self.ledger)

    def flow(self, name: str, *assets: str) -> Flow:
        flow = a_flow(
            TENANT,
            name=name,
            account_id=ACCOUNT,
            status=FlowStatus.ACTIVE,
            configuration=a_configuration(assets=assets),
        )
        self.store.flows.append(flow)
        return flow


def held(coin: str, size: str, side: PositionSide = PositionSide.LONG) -> Position:
    entry = Decimal(100)
    return Position(coin, side, Decimal(size), 3, entry, entry, Decimal(0), None)


def test_each_shared_asset_comes_with_its_net_quantity_and_the_quota_of_each_flow() -> None:
    bench = Bench()
    beta, alfa = bench.flow("beta", "SOL"), bench.flow("alfa", "SOL")
    bench.ledger.quotas[ACCOUNT] = (
        AssetQuota(beta.id, "SOL", Decimal(-4), Decimal(110), 2),
        AssetQuota(alfa.id, "SOL", Decimal(10), Decimal(100), 3),
    )

    assert bench.use_case.execute(ACCOUNT, (held("SOL", "6"),)) == (
        SharedHolding(
            "SOL",
            Decimal(6),
            (
                FlowHolding(alfa.id.value, "alfa", Decimal(10), Decimal(100), 3),
                FlowHolding(beta.id.value, "beta", Decimal(-4), Decimal(110), 2),
            ),
        ),
    )


def test_a_position_of_an_asset_just_shared_is_the_quota_of_the_flow_that_opened_it() -> None:
    bench = Bench()
    alfa, _beta = bench.flow("alfa", "SOL"), bench.flow("beta", "SOL")
    bench.ledger.expect(alfa.id, "SOL", Decimal(-2))

    (holding,) = bench.use_case.execute(ACCOUNT, (held("SOL", "2", PositionSide.SHORT),))

    assert (holding.size, [quota.flow_name for quota in holding.quotas]) == (Decimal(-2), ["alfa"])


def test_an_account_without_shared_assets_has_none() -> None:
    bench = Bench()
    bench.flow("alfa", "SOL")

    assert bench.use_case.execute(ACCOUNT, (held("SOL", "1"),)) == ()


def test_a_quota_left_by_a_flow_no_longer_listed_keeps_the_sum_and_shows_its_identifier() -> None:
    bench = Bench()
    alfa, _beta = bench.flow("alfa", "SOL"), bench.flow("beta", "SOL")
    gone = FlowId.new()
    bench.ledger.quotas[ACCOUNT] = (
        AssetQuota(alfa.id, "SOL", Decimal(1), Decimal(100), 1),
        AssetQuota(gone, "SOL", Decimal(2), Decimal(100), 1),
    )

    (holding,) = bench.use_case.execute(ACCOUNT, (held("SOL", "3"),))

    assert (holding.size, {quota.flow_name for quota in holding.quotas}) == (Decimal(3), {"alfa", str(gone.value)})
