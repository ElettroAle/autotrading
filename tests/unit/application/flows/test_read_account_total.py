"""The total of an account, read from the readings of its flows (R2.2.9, ADR
vista-complessiva-del-conto-come-lettura-dalle-letture-registrate)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from autotrading.application.flows.errors import FlowAccountNotFoundError
from autotrading.application.flows.ports import OpenPositionRecords
from autotrading.application.flows.read_account_total import (
    AccountTotalReadings,
    ReadAccountTotalCommand,
    ReadAccountTotalUseCase,
)
from autotrading.application.flows.read_flow_state import ReadFlowStateUseCase
from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.errors import InvalidStatisticsPeriodError
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.account_activity import FakeAccountActivityAdapter
from tests.fakes.equity_snapshots import EquitySnapshotStore, InMemoryEquitySnapshotRepositoryAdapter
from tests.fakes.exit_plan_repository import ExitPlanStore, InMemoryExitPlanRepositoryAdapter
from tests.fakes.flow_account import FakeFlowAccountAdapter
from tests.fakes.flow_ledger import InMemoryFlowLedgerAdapter
from tests.fakes.flow_protection_levels import InMemoryFlowProtectionLevelsAdapter
from tests.fakes.flow_repository import FlowStore, InMemoryFlowRepositoryAdapter
from tests.fakes.flow_waiting_orders import InMemoryFlowWaitingOrdersAdapter
from tests.fakes.protection_repository import ProtectionStore
from tests.fakes.waiting_orders import WaitingOrderStore
from tests.fakes.watched_positions import InMemoryWatchedPositionsAdapter, WatchedPositionStore
from tests.support.activity import CURRENCY, a_position, account_readings, an_activity
from tests.support.closings import closing_readings
from tests.support.flows import a_configuration, a_flow

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
TENANT = TenantId.new()
ACCOUNT = uuid4()


def _directory() -> FakeFlowAccountAdapter:
    directory = FakeFlowAccountAdapter()
    directory.exchanges[ACCOUNT] = "hyperliquid"
    return directory


class Bench:
    def __init__(self) -> None:
        self.store = FlowStore()
        self.activity = FakeAccountActivityAdapter()
        self.equity = EquitySnapshotStore()
        self.snapshots = InMemoryEquitySnapshotRepositoryAdapter(self.equity, TENANT)
        flows = InMemoryFlowRepositoryAdapter(self.store, TENANT)
        flow_state = ReadFlowStateUseCase(
            flows,
            account_readings(self.activity),
            InMemoryFlowLedgerAdapter(),
            OpenPositionRecords(
                InMemoryExitPlanRepositoryAdapter(ExitPlanStore(), TENANT),
                InMemoryFlowProtectionLevelsAdapter(ProtectionStore(), TENANT),
                InMemoryWatchedPositionsAdapter(WatchedPositionStore(), FlowStore(), TENANT),
                InMemoryFlowWaitingOrdersAdapter(WaitingOrderStore(), TENANT),
            ),
            closing_readings(TENANT),
        )
        self.use_case = ReadAccountTotalUseCase(
            flows,
            _directory(),
            AccountTotalReadings(flow_state, self.snapshots),
            CURRENCY,
            lambda: NOW,
        )
        self.activity.activities[ACCOUNT] = an_activity(
            positions=(a_position("BTC", unrealized_pnl=Decimal(30)),),
        )

    def flow(
        self, name: str, *, status: FlowStatus = FlowStatus.STOPPED, account: UUID = ACCOUNT, asset: str = "BTC"
    ) -> Flow:
        flow = a_flow(
            TENANT,
            name=name,
            status=status,
            account_id=account,
            configuration=a_configuration(assets=(asset,), allocated_capital=Decimal(100)),
        )
        self.store.flows.append(flow)
        return flow

    def recorded(self, flow: Flow, ago: timedelta, unrealized: int) -> None:
        zero = Decimal(0)
        self.snapshots.record(
            EquitySnapshot(flow.id.value, NOW - ago, Decimal(100), zero, Decimal(unrealized), zero, zero)
        )


def test_reads_the_flows_that_hold_the_account() -> None:
    bench = Bench()
    alfa = bench.flow("alfa")
    bench.flow("beta", asset="ETH")
    bench.flow("bozza", status=FlowStatus.DRAFT, asset="SOL")
    bench.flow("vecchio", status=FlowStatus.ARCHIVED, asset="SOL")
    bench.flow("altrove", account=uuid4(), asset="SOL")
    bench.recorded(alfa, timedelta(days=1), 10)

    total = bench.use_case.execute(ReadAccountTotalCommand(ACCOUNT))

    assert [each.flow_name for each in total.flows] == ["alfa", "beta"]
    assert (total.currency, total.value, total.gain) == (CURRENCY, Decimal(230), Decimal(20))
    assert [asset.asset for asset in total.assets] == ["BTC"]
    assert [point.value for point in total.points] == [Decimal(210), Decimal(230)]


def test_the_period_narrows_the_gain_and_the_line() -> None:
    bench = Bench()
    alfa = bench.flow("alfa")
    bench.recorded(alfa, timedelta(days=20), 0)
    bench.recorded(alfa, timedelta(days=2), 25)

    total = bench.use_case.execute(ReadAccountTotalCommand(ACCOUNT, "7d"))

    assert total.gain == Decimal(5)
    assert [point.value for point in total.points] == [Decimal(125), Decimal(130)]


def test_a_period_ended_stays_on_what_was_recorded() -> None:
    bench = Bench()
    alfa = bench.flow("alfa")
    bench.flow("beta", asset="ETH")
    bench.recorded(alfa, timedelta(days=5), 0)
    bench.recorded(alfa, timedelta(days=4), 7)

    total = bench.use_case.execute(
        ReadAccountTotalCommand(ACCOUNT, "range", NOW - timedelta(days=6), NOW - timedelta(days=3))
    )

    assert total.gain == Decimal(7)
    assert [point.value for point in total.points] == [Decimal(100), Decimal(107)]


def test_rejects_an_account_the_tenant_lacks() -> None:
    with pytest.raises(FlowAccountNotFoundError):
        Bench().use_case.execute(ReadAccountTotalCommand(uuid4()))


def test_rejects_an_unknown_period() -> None:
    with pytest.raises(InvalidStatisticsPeriodError):
        Bench().use_case.execute(ReadAccountTotalCommand(ACCOUNT, "2w"))
