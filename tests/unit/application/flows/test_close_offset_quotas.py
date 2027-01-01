from decimal import Decimal
from uuid import uuid4

from autotrading.application.flows.close_offset_quotas import CloseOffsetQuotasUseCase
from autotrading.application.flows.record_account_executions import RecordAccountExecutionsUseCase
from autotrading.domain.flows.asset_quota import AssetQuota
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.account_activity import FakeAccountActivityAdapter
from tests.fakes.flow_ledger import InMemoryFlowLedgerAdapter
from tests.fakes.flow_repository import FlowStore, InMemoryFlowRepositoryAdapter
from tests.fakes.platform_orders import InMemoryPlatformOrdersAdapter
from tests.support.activity import READ_AT
from tests.support.flows import a_configuration, a_flow

TENANT = TenantId(uuid4())
ACCOUNT = uuid4()


class Bench:
    """SOL shared by alfa and beta, each with a quota of the size given, entered at 100."""

    def __init__(self, alfa: str, beta: str) -> None:
        self.store = FlowStore()
        self.ledger = InMemoryFlowLedgerAdapter()
        activity = FakeAccountActivityAdapter()
        flows = InMemoryFlowRepositoryAdapter(self.store, TENANT)
        record = RecordAccountExecutionsUseCase(flows, activity, InMemoryPlatformOrdersAdapter(), self.ledger, activity)
        self.use_case = CloseOffsetQuotasUseCase(flows, record, self.ledger, lambda: READ_AT)
        self.alfa, self.beta = self._flow(), self._flow()
        self.ledger.quotas[ACCOUNT] = tuple(
            AssetQuota(flow.id, "SOL", Decimal(size), Decimal(100), 1)
            for flow, size in ((self.alfa, alfa), (self.beta, beta))
        )

    def _flow(self) -> Flow:
        flow = a_flow(
            TENANT, account_id=ACCOUNT, status=FlowStatus.ACTIVE, configuration=a_configuration(assets=("SOL",))
        )
        self.store.flows.append(flow)
        return flow


def test_quotas_that_cancel_each_other_out_close_at_the_price_given() -> None:
    bench = Bench("10", "-10")

    closing = bench.use_case.execute(ACCOUNT, "SOL", Decimal(1), Decimal(130))

    assert closing is not None
    assert (closing.size, closing.realized_pnl, closing.executed_at) == (Decimal(10), Decimal(0), READ_AT)
    assert bench.ledger.quotas_of(ACCOUNT) == ()
    assert [
        (entry.execution.order_id, entry.flow_pnl)
        for flow in (bench.alfa, bench.beta)
        for entry in bench.ledger.entries_of(flow.id)
    ] == [(closing.order_id, Decimal(300)), (closing.order_id, Decimal(-300))]


def test_quotas_with_a_net_position_are_not_closed_without_an_order() -> None:
    bench = Bench("10", "-4")

    assert bench.use_case.execute(ACCOUNT, "SOL", Decimal(1), Decimal(130)) is None
    assert bench.ledger.entries_of(bench.alfa.id) == []


def test_an_asset_without_quotas_has_nothing_to_close() -> None:
    assert Bench("10", "-10").use_case.execute(ACCOUNT, "BTC", Decimal(1), Decimal(130)) is None
