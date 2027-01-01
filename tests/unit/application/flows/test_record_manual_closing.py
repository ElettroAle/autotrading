import logging
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from autotrading.application.flows.record_manual_closing import QuotaClosings, RecordManualClosingUseCase
from autotrading.domain.flows.closed_position import CloseReason, PositionEnd
from autotrading.domain.flows.exit_plan import ExitPlan
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.ledger import AccountLedger, ExecutionKind, LedgerEntry
from autotrading.domain.flows.stop_outcome import ClosingFill, PositionOpening
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.closed_position_repository import ClosedPositionStore, InMemoryClosedPositionRepositoryAdapter
from tests.fakes.exit_plan_repository import ExitPlanStore, InMemoryExitPlanRepositoryAdapter
from tests.fakes.flow_ledger import InMemoryFlowLedgerAdapter
from tests.fakes.flow_repository import FlowStore, InMemoryFlowRepositoryAdapter
from tests.fakes.position_closed_notices import FakePositionClosedNoticeAdapter
from tests.support.activity import a_fill
from tests.support.flows import a_configuration, a_flow

TENANT = TenantId(uuid4())
ACCOUNT = uuid4()
OPENED = datetime(2026, 11, 12, 8, 0, tzinfo=UTC)
ORDER = uuid4()
CLOSED = datetime(2026, 11, 12, 9, 45, tzinfo=UTC)
FILL = ClosingFill(Decimal(102000), CLOSED, Decimal("0.05"))
OPENING = PositionOpening(TradeSide.LONG, 2, Decimal(50), PositionEnd(Decimal(100000), OPENED, OPENED), Decimal("0.03"))


class KnownOpenings:
    """The last opening of each flow on each asset, as the orders the platform recorded give it."""

    def __init__(self) -> None:
        self.openings: dict[tuple[FlowId, str], PositionOpening] = {}

    def last_opening(self, flow_id: FlowId, asset: str) -> PositionOpening | None:
        return self.openings.get((flow_id, asset))


@dataclass(frozen=True, slots=True)
class Reported:
    """What the orders context reports of a closing a user asked: nothing while the exchange did not confirm it."""

    average_price: Decimal | None = None
    executed_at: datetime | None = None
    fee: Decimal | None = None
    realized_pnl: Decimal | None = None
    order_id: UUID = ORDER


CONFIRMED = Reported(Decimal(102000), CLOSED, Decimal("0.05"))


class FakeRecording:
    def __init__(self) -> None:
        self.recorded: list[UUID] = []

    def record(self, account_id: UUID) -> None:
        self.recorded.append(account_id)


class Bench:
    def __init__(self) -> None:
        self.store = FlowStore()
        self.history = ClosedPositionStore()
        self.openings = KnownOpenings()
        self.notices = FakePositionClosedNoticeAdapter()
        self.exit_plans = InMemoryExitPlanRepositoryAdapter(ExitPlanStore(), TENANT)
        self.ledger = InMemoryFlowLedgerAdapter()
        self.recording = FakeRecording()
        self.use_case = RecordManualClosingUseCase(
            InMemoryFlowRepositoryAdapter(self.store, TENANT),
            self.openings,
            InMemoryClosedPositionRepositoryAdapter(self.history, TENANT),
            self.notices,
            self.exit_plans,
            QuotaClosings(self.recording, self.ledger),
        )

    def flow(
        self, assets: tuple[str, ...] = ("BTC",), status: FlowStatus = FlowStatus.ACTIVE, account: UUID = ACCOUNT
    ) -> Flow:
        flow = a_flow(TENANT, status=status, account_id=account, configuration=a_configuration(assets=assets))
        self.store.flows.append(flow)
        return flow

    def record(self, asset: str = "BTC", account: UUID = ACCOUNT) -> None:
        self.use_case.execute(account, asset, CONFIRMED)


@pytest.fixture
def bench() -> Bench:
    return Bench()


def test_a_position_of_a_flow_closed_by_hand_enters_its_history_with_the_manual_reason_then_is_told(
    bench: Bench,
) -> None:
    flow = bench.flow(("ETH", "BTC"))
    bench.openings.openings[flow.id, "BTC"] = OPENING

    bench.record()

    position = OPENING.closed(flow, "BTC", FILL, CloseReason.MANUAL)
    assert bench.history.positions == [position]
    assert bench.notices.told == [(flow.name.value, "BTC", position.pnl, "comando manuale")]


@pytest.mark.parametrize("status", [FlowStatus.ACTIVE, FlowStatus.PAUSED, FlowStatus.STOPPED])
def test_the_flow_that_owns_the_asset_on_the_account_takes_the_closing(bench: Bench, status: FlowStatus) -> None:
    bench.flow(("ETH",))
    bench.flow(("BTC",), account=uuid4())
    owner = bench.flow(("BTC",), status=status)
    bench.openings.openings[owner.id, "BTC"] = OPENING

    bench.record()

    assert [position.flow_id for position in bench.history.positions] == [owner.id]


def test_an_archived_flow_does_not_take_the_closing(bench: Bench) -> None:
    archived = bench.flow(status=FlowStatus.ARCHIVED)
    bench.openings.openings[archived.id, "BTC"] = OPENING

    bench.record()

    assert bench.history.positions == []


def test_an_asset_no_flow_trades_on_the_account_has_no_history(bench: Bench) -> None:
    flow = bench.flow(("ETH",))
    bench.openings.openings[flow.id, "BTC"] = OPENING

    bench.record()

    assert bench.history.positions == []


def test_a_position_the_flow_never_opened_has_no_history(bench: Bench, caplog: pytest.LogCaptureFixture) -> None:
    flow = bench.flow()

    with caplog.at_level(logging.WARNING, logger="autotrading.flows"):
        bench.record()

    assert bench.history.positions == []
    assert bench.notices.told == []
    (record,) = caplog.records
    assert record.getMessage() == "posizione chiusa a mano senza apertura del flusso"
    assert (record.__dict__["flow_id"], record.__dict__["asset"]) == (str(flow.id.value), "BTC")


def test_a_closing_not_confirmed_by_the_exchange_enters_no_history(bench: Bench) -> None:
    flow = bench.flow()
    bench.openings.openings[flow.id, "BTC"] = OPENING

    bench.use_case.execute(ACCOUNT, "BTC", Reported())

    assert bench.history.positions == []
    assert bench.notices.told == []


PLAN = ExitPlan(Decimal(110000), Decimal(95000), "chiusura sotto 97000")


@pytest.mark.parametrize("opened", [True, False])
def test_a_manual_closing_ends_the_exit_plan_of_the_position(bench: Bench, *, opened: bool) -> None:
    flow = bench.flow()
    bench.exit_plans.save(flow.id, "BTC", PLAN)
    if opened:
        bench.openings.openings[flow.id, "BTC"] = OPENING

    bench.record()

    assert bench.exit_plans.current(flow.id, "BTC") is None


def test_a_manual_closing_not_confirmed_keeps_the_exit_plan(bench: Bench) -> None:
    flow = bench.flow()
    bench.exit_plans.save(flow.id, "BTC", PLAN)

    bench.use_case.execute(ACCOUNT, "BTC", Reported())

    assert bench.exit_plans.current(flow.id, "BTC") == PLAN


def test_a_closing_of_a_shared_asset_enters_each_history_with_the_fee_and_pnl_of_its_quota() -> None:
    bench = Bench()
    alfa, beta, untouched = bench.flow(), bench.flow(), bench.flow()
    for flow in (alfa, beta, untouched):
        bench.openings.openings[flow.id, "BTC"] = OPENING
    for number, (flow, pnl) in enumerate(((alfa, "20"), (beta, "-8"))):
        fill = replace(a_fill("BTC", ORDER, fill_id=str(number)), fee=Decimal("0.02"), executed_at=CLOSED)
        bench.ledger.record(
            ACCOUNT,
            AccountLedger(
                (LedgerEntry(fill, flow.id, ExecutionKind.ACCOUNT_CLOSING, quota_pnl=Decimal(pnl), share=True),), ()
            ),
            CLOSED,
        )

    bench.record()

    assert bench.recording.recorded == [ACCOUNT]
    assert [(each.flow_id, each.pnl, each.fees) for each in bench.history.positions] == [
        (alfa.id, Decimal(20), Decimal("0.05")),
        (beta.id, Decimal(-8), Decimal("0.05")),
    ]
