"""The quota the platform closed at its stop enters the history of its flow, and only the protections of the flow
leave (R1.1.10, R1.7.2, ADR stop-delle-quote-sull-exchange-e-sorvegliati)."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from autotrading.application.flows.record_protection_closing import RecordProtectionClosingUseCase
from autotrading.application.flows.record_quota_stop_closing import RecordQuotaStopClosingUseCase
from autotrading.domain.flows.account_reconciliation import ProtectionClosing
from autotrading.domain.flows.closed_position import CloseReason
from autotrading.domain.orders.execution import Execution
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.closed_position_repository import ClosedPositionStore, InMemoryClosedPositionRepositoryAdapter
from tests.fakes.exit_plan_repository import ExitPlanStore, InMemoryExitPlanRepositoryAdapter
from tests.fakes.flow_openings import InMemoryFlowOpeningsAdapter
from tests.fakes.flow_repository import FlowStore, InMemoryFlowRepositoryAdapter
from tests.fakes.order_repository import InMemoryOrderRepositoryAdapter
from tests.fakes.position_closed_notices import FakePositionClosedNoticeAdapter
from tests.fakes.protection_cancellation import FakeProtectionCancellationAdapter
from tests.support.flows import a_flow

TENANT = TenantId(uuid4())
AT = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)


def test_the_closing_of_a_quota_is_told_as_a_stop_loss_and_cancels_the_protections_of_its_flow_alone() -> None:
    store = FlowStore()
    flow = a_flow(TENANT, name="alfa")
    store.flows.append(flow)
    notices, cancellation = FakePositionClosedNoticeAdapter(), FakeProtectionCancellationAdapter()
    recording = RecordProtectionClosingUseCase(
        InMemoryFlowRepositoryAdapter(store, TENANT),
        InMemoryFlowOpeningsAdapter(InMemoryOrderRepositoryAdapter()),
        InMemoryClosedPositionRepositoryAdapter(ClosedPositionStore(), TENANT),
        notices,
        InMemoryExitPlanRepositoryAdapter(ExitPlanStore(), TENANT),
        cancellation,
    )
    fill = Execution(Decimal(4), Decimal(130), Decimal(1), Decimal(-120), AT)

    RecordQuotaStopClosingUseCase(recording).execute(flow.id.value, "SOL", "STOP_LOSS", fill)

    assert notices.told == [("alfa", "SOL", Decimal(-120), CloseReason.STOP_LOSS.value)]
    assert cancellation.of_flows == [flow.id.value]
    recording.execute(ProtectionClosing(flow.id, "SOL", CloseReason.STOP_LOSS, Decimal(0), Decimal(0), AT))
    assert cancellation.of_flows == [flow.id.value, None]
