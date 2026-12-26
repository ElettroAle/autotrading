"""The curve a period of a flow is measured on, read for the statistics and the ranking (ADR
periodo-chiuso-sul-valore-attuale-del-flusso)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from autotrading.application.flows.read_period_curve import ReadPeriodCurveCommand, ReadPeriodCurveUseCase
from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.statistics_period import TimeWindow
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.account_activity import FakeAccountActivityAdapter
from tests.fakes.equity_snapshots import EquitySnapshotStore, InMemoryEquitySnapshotRepositoryAdapter
from tests.fakes.flow_ledger import InMemoryFlowLedgerAdapter
from tests.fakes.flow_repository import FlowStore, InMemoryFlowRepositoryAdapter
from tests.support.flow_state_reading import a_flow_state_reader
from tests.support.flow_values import totals_worth
from tests.support.flows import a_flow

NOW = datetime(2026, 12, 22, 21, 51, tzinfo=UTC)
TENANT = TenantId.new()
ZERO = Decimal(0)


class Bench:
    def __init__(self) -> None:
        self.store = FlowStore()
        self.equity = EquitySnapshotStore()
        self.activity = FakeAccountActivityAdapter()
        self.ledger = InMemoryFlowLedgerAdapter()
        flows = InMemoryFlowRepositoryAdapter(self.store, TENANT)
        self.use_case = ReadPeriodCurveUseCase(
            InMemoryEquitySnapshotRepositoryAdapter(self.equity, TENANT),
            a_flow_state_reader(flows, self.activity, self.ledger, TENANT),
        )

    def flow(self) -> Flow:
        flow = a_flow(TENANT)
        self.store.flows.append(flow)
        return flow

    def recorded(self, flow: Flow, at: datetime, equity: str) -> None:
        snapshot = EquitySnapshot(flow.id.value, at, Decimal(equity), ZERO, ZERO, ZERO, ZERO)
        InMemoryEquitySnapshotRepositoryAdapter(self.equity, TENANT).record(snapshot)

    def worth_now(self, flow: Flow, value: str) -> None:
        self.ledger.totals[flow.id] = totals_worth(flow, Decimal(value))

    def curve(self, flow: Flow, window: TimeWindow) -> list[Decimal]:
        return [point.equity for point in self.use_case.execute(ReadPeriodCurveCommand(flow.id, window, NOW))]


@pytest.fixture
def bench() -> Bench:
    return Bench()


def test_a_window_reaching_now_closes_on_the_value_of_the_flow_read_now(bench: Bench) -> None:
    flow = bench.flow()
    bench.recorded(flow, NOW - timedelta(days=1), "1000")
    bench.worth_now(flow, "960")

    assert bench.curve(flow, TimeWindow(NOW - timedelta(days=7))) == [Decimal(1000), Decimal(960)]


def test_the_equity_is_read_up_to_now_included(bench: Bench) -> None:
    # ADR indice-delle-previsioni-in-attesa-e-patrimonio-con-limite-superiore: the read is bounded by the clock.
    flow = bench.flow()
    bench.recorded(flow, NOW - timedelta(days=1), "1000")
    bench.recorded(flow, NOW, "1010")
    bench.recorded(flow, NOW + timedelta(days=1), "5000")
    bench.worth_now(flow, "1020")

    assert bench.curve(flow, TimeWindow()) == [Decimal(1000), Decimal(1010), Decimal(1020)]


def test_a_window_ending_before_now_reads_neither_the_account_nor_the_ledger(bench: Bench) -> None:
    flow = bench.flow()
    bench.recorded(flow, NOW - timedelta(days=3), "1000")
    bench.recorded(flow, NOW - timedelta(days=2), "1100")
    bench.activity.reachable = False

    curve = bench.curve(flow, TimeWindow(NOW - timedelta(days=4), NOW - timedelta(days=1)))

    assert curve == [Decimal(1000), Decimal(1100)]
    assert bench.activity.read == []


def test_a_flow_without_equity_in_the_window_is_not_read(bench: Bench) -> None:
    flow = bench.flow()
    bench.recorded(flow, NOW - timedelta(days=3), "1000")

    assert bench.curve(flow, TimeWindow(NOW - timedelta(hours=24))) == []
    assert bench.activity.read == []
