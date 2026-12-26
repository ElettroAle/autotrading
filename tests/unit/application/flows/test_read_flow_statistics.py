from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from autotrading.application.flows.errors import FlowNotFoundError
from autotrading.application.flows.read_flow_statistics import ReadFlowStatisticsCommand, ReadFlowStatisticsUseCase
from autotrading.application.flows.read_period_curve import ReadPeriodCurveUseCase
from autotrading.domain.flows.call_cost import CallCost
from autotrading.domain.flows.capital_change import CapitalChange, CapitalChangeReason
from autotrading.domain.flows.closed_position import ClosedPosition, CloseReason, PositionEnd
from autotrading.domain.flows.cycle_record import CycleOutcome, CycleRecord
from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.errors import InvalidStatisticsPeriodError
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.tenancy.tenant_id import TenantId
from autotrading.domain.tenancy.user_id import UserId
from tests.fakes.account_activity import FakeAccountActivityAdapter
from tests.fakes.closed_position_repository import ClosedPositionStore, InMemoryClosedPositionRepositoryAdapter
from tests.fakes.cycles import InMemoryCycleHistoryAdapter, InMemoryCycleRepositoryAdapter
from tests.fakes.equity_snapshots import EquitySnapshotStore, InMemoryEquitySnapshotRepositoryAdapter
from tests.fakes.flow_ledger import InMemoryFlowLedgerAdapter
from tests.fakes.flow_repository import FlowStore, InMemoryFlowRepositoryAdapter
from tests.support.flow_state_reading import a_flow_state_reader
from tests.support.flow_values import totals_worth
from tests.support.flows import a_flow

NOW = datetime(2026, 11, 14, 12, tzinfo=UTC)
TENANT = TenantId.new()


class Platform:
    def __init__(self) -> None:
        self.flows = FlowStore()
        self.positions = ClosedPositionStore()
        self.cycles = InMemoryCycleRepositoryAdapter()
        self.equity = EquitySnapshotStore()
        self.activity = FakeAccountActivityAdapter()
        self.ledger = InMemoryFlowLedgerAdapter()

    def flow(self, tenant_id: TenantId = TENANT) -> Flow:
        flow = a_flow(tenant_id)
        self.flows.flows.append(flow)
        return flow

    def close(self, flow: Flow, net_pnl: str, closed_at: datetime, fees: str = "0") -> None:
        self.positions.positions.append(
            ClosedPosition(
                tenant_id=flow.tenant_id,
                flow_id=flow.id,
                asset="BTC",
                side=TradeSide.LONG,
                leverage=2,
                margin=Decimal(50),
                opening=PositionEnd(Decimal(100), closed_at - timedelta(hours=1)),
                closing=PositionEnd(Decimal(100), closed_at),
                fees=Decimal(fees),
                reason=CloseReason.AGENT,
                realized_pnl=Decimal(net_pnl) + Decimal(fees),
            )
        )

    def call_model(self, flow: Flow, cost: str, planned_at: datetime) -> None:
        call = CallCost(10, 10, Decimal(cost))
        self.cycles.record(CycleRecord(flow.id.value, planned_at, CycleOutcome.COMPLETED, cost=call))

    def worth(self, flow: Flow, value: str, planned_at: datetime) -> None:
        zero = Decimal(0)
        snapshot = EquitySnapshot(flow.id.value, planned_at, Decimal(value), zero, zero, zero, zero)
        self.equity.snapshots[flow.tenant_id, flow.id.value, planned_at] = snapshot

    def worth_now(self, flow: Flow, value: str) -> None:
        """The value of the flow read now: its capital, what its ledger realized, less the profits cashed out."""
        changes = self.flows.capital_changes.get(flow.id, [])
        self.ledger.totals[flow.id] = totals_worth(flow, Decimal(value), changes)

    def cash_out(self, flow: Flow, amount: str, value_before: str, changed_at: datetime) -> None:
        capital = flow.configuration.assigned_capital
        change = CapitalChange(
            flow.id,
            changed_at,
            capital,
            capital,
            UserId("anna"),
            CapitalChangeReason.CASH_OUT,
            Decimal(amount),
            value_before=Decimal(value_before),
            cashed_profit=Decimal(amount),
        )
        self.flows.capital_changes.setdefault(flow.id, []).append(change)

    def use_case(self) -> ReadFlowStatisticsUseCase:
        flows = InMemoryFlowRepositoryAdapter(self.flows, TENANT)
        return ReadFlowStatisticsUseCase(
            flows,
            InMemoryClosedPositionRepositoryAdapter(self.positions, TENANT),
            InMemoryCycleHistoryAdapter(self.cycles, self.flows, TENANT),
            ReadPeriodCurveUseCase(
                InMemoryEquitySnapshotRepositoryAdapter(self.equity, TENANT),
                a_flow_state_reader(flows, self.activity, self.ledger, TENANT),
            ),
            lambda: NOW,
        )


@pytest.fixture
def platform() -> Platform:
    return Platform()


def test_the_statistics_of_the_whole_life_count_every_closed_position_and_every_call(platform: Platform) -> None:
    flow = platform.flow()
    platform.close(flow, "20", NOW - timedelta(days=40), fees="1")
    platform.close(flow, "-4", NOW - timedelta(days=1), fees="2")
    platform.call_model(flow, "1.00", NOW - timedelta(days=40))
    platform.call_model(flow, "0.20", NOW - timedelta(days=1))

    statistics = platform.use_case().execute(ReadFlowStatisticsCommand(flow.id.value))

    assert (statistics.won, statistics.lost, statistics.operations) == (1, 1, 2)
    assert statistics.total_fees == Decimal(3)
    assert statistics.model_cost_usd == Decimal("1.20")


def test_the_last_7_days_leave_out_what_happened_before(platform: Platform) -> None:
    flow = platform.flow()
    platform.close(flow, "20", NOW - timedelta(days=8))
    platform.close(flow, "-4", NOW - timedelta(days=6))
    platform.call_model(flow, "1.00", NOW - timedelta(days=8))
    platform.call_model(flow, "0.20", NOW - timedelta(days=6))

    statistics = platform.use_case().execute(ReadFlowStatisticsCommand(flow.id.value, "7d"))

    assert (statistics.won, statistics.lost, statistics.operations) == (0, 1, 1)
    assert statistics.model_cost_usd == Decimal("0.20")


def test_a_range_holds_its_first_and_last_minute(platform: Platform) -> None:
    flow = platform.flow()
    for day in (9, 10, 12, 13):
        platform.close(flow, "1", datetime(2026, 11, day, 23, 59, tzinfo=UTC))

    command = ReadFlowStatisticsCommand(
        flow.id.value, "range", datetime(2026, 11, 10, tzinfo=UTC), datetime(2026, 11, 12, 23, 59, tzinfo=UTC)
    )
    statistics = platform.use_case().execute(command)

    assert statistics.operations == 2


def test_the_positions_and_the_calls_of_another_flow_do_not_count(platform: Platform) -> None:
    flow, other = platform.flow(), platform.flow()
    platform.close(other, "20", NOW - timedelta(days=1))
    platform.call_model(other, "1.00", NOW - timedelta(days=1))

    statistics = platform.use_case().execute(ReadFlowStatisticsCommand(flow.id.value))

    assert statistics.operations == 0
    assert statistics.win_rate_percent is None
    assert statistics.model_cost_usd == Decimal(0)


def test_a_flow_of_another_tenant_does_not_exist(platform: Platform) -> None:
    other = platform.flow(TenantId.new())

    with pytest.raises(FlowNotFoundError):
        platform.use_case().execute(ReadFlowStatisticsCommand(other.id.value))


def test_an_invalid_period_is_rejected_before_reading_the_flow(platform: Platform) -> None:
    other = platform.flow(TenantId.new())

    with pytest.raises(InvalidStatisticsPeriodError):
        platform.use_case().execute(ReadFlowStatisticsCommand(other.id.value, "1y"))


def test_the_return_is_the_one_of_the_period_across_its_changes_of_the_capital(platform: Platform) -> None:
    flow = platform.flow()
    platform.worth(flow, "800", NOW - timedelta(days=20))
    platform.worth(flow, "1000", NOW - timedelta(days=6))
    platform.cash_out(flow, "100", "1100", NOW - timedelta(days=3))
    platform.worth_now(flow, "1050")

    statistics = platform.use_case().execute(ReadFlowStatisticsCommand(flow.id.value, "7d"))

    assert statistics.return_percent == Decimal("15.50")


def test_the_return_of_the_whole_life_starts_at_the_first_value(platform: Platform) -> None:
    flow = platform.flow()
    platform.worth(flow, "800", NOW - timedelta(days=20))
    platform.cash_out(flow, "100", "1100", NOW - timedelta(days=3))
    platform.worth_now(flow, "1050")

    statistics = platform.use_case().execute(ReadFlowStatisticsCommand(flow.id.value))

    assert statistics.return_percent == Decimal("44.38")


def test_the_return_is_not_available_without_values_in_the_period(platform: Platform) -> None:
    flow = platform.flow()
    platform.worth(flow, "800", NOW - timedelta(days=20))

    statistics = platform.use_case().execute(ReadFlowStatisticsCommand(flow.id.value, "7d"))

    assert statistics.return_percent is None


def test_the_values_of_another_flow_do_not_count(platform: Platform) -> None:
    flow, other = platform.flow(), platform.flow()
    platform.worth(other, "800", NOW - timedelta(days=1))
    platform.worth_now(other, "900")

    statistics = platform.use_case().execute(ReadFlowStatisticsCommand(flow.id.value))

    assert statistics.return_percent is None


# ADR periodo-chiuso-sul-valore-attuale-del-flusso: a period reaching now ends at the value of the flow read now.
def test_the_return_of_a_period_reaching_now_ends_at_the_value_of_the_flow_now(platform: Platform) -> None:
    flow = platform.flow()
    platform.worth(flow, "1000", NOW - timedelta(days=1))
    platform.worth_now(flow, "960")

    statistics = platform.use_case().execute(ReadFlowStatisticsCommand(flow.id.value, "7d"))

    assert statistics.return_percent == Decimal("-4.00")


def test_the_return_of_a_range_ended_before_now_stays_on_its_cycles_without_reading_the_account(
    platform: Platform,
) -> None:
    flow = platform.flow()
    platform.worth(flow, "1000", NOW - timedelta(days=3))
    platform.worth(flow, "1100", NOW - timedelta(days=2))
    platform.worth_now(flow, "900")
    platform.activity.reachable = False

    command = ReadFlowStatisticsCommand(flow.id.value, "range", NOW - timedelta(days=4), NOW - timedelta(days=1))
    statistics = platform.use_case().execute(command)

    assert statistics.return_percent == Decimal("10.00")
    assert platform.activity.read == []


def test_a_period_without_values_does_not_read_the_account(platform: Platform) -> None:
    flow = platform.flow()
    platform.activity.reachable = False

    statistics = platform.use_case().execute(ReadFlowStatisticsCommand(flow.id.value, "7d"))

    assert statistics.return_percent is None
