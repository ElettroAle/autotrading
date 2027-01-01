"""The accounts and the flows of "anna" as the scenarios of the attribution build them (F1.6).

The scenarios run on the use cases of the flows context with the fakes of their ports: the exchange shows what a
step puts on the account, and the platform orders are those a step says a flow sent.
"""

from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from pytest_bdd import parsers

from autotrading.application.flows.notify_unattributable import NotifyUnattributableUseCase, UnattributableNotices
from autotrading.application.flows.ports import OpenPositionRecords, ReconciliationAlarmPorts
from autotrading.application.flows.read_flow_state import ReadFlowStateCommand, ReadFlowStateUseCase
from autotrading.application.flows.reconcile_account import ReconcileAccountCommand, ReconcileAccountUseCase
from autotrading.application.flows.record_account_executions import (
    RecordAccountExecutionsCommand,
    RecordAccountExecutionsUseCase,
)
from autotrading.domain.flows.account_activity import AccountActivity, AccountPosition
from autotrading.domain.flows.account_reconciliation import AccountReading
from autotrading.domain.flows.closed_position import CloseReason
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.flow_state import FlowState
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.ledger import BalanceMovement, Execution, FlowTotals
from autotrading.domain.flows.unattributable import UnattributableItem
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.account_activity import FakeAccountActivityAdapter
from tests.fakes.account_thresholds import FakeAccountThresholdsAdapter
from tests.fakes.alert_repository import InMemoryAlertRepositoryAdapter
from tests.fakes.closed_positions import InMemoryClosedPositionsAdapter
from tests.fakes.exit_plan_repository import ExitPlanStore, InMemoryExitPlanRepositoryAdapter
from tests.fakes.flow_ledger import InMemoryFlowLedgerAdapter
from tests.fakes.flow_protection_levels import InMemoryFlowProtectionLevelsAdapter
from tests.fakes.flow_repository import FlowStore, InMemoryFlowRepositoryAdapter
from tests.fakes.flow_waiting_orders import InMemoryFlowWaitingOrdersAdapter
from tests.fakes.platform_orders import InMemoryPlatformOrdersAdapter
from tests.fakes.protection_closings import InMemoryProtectionClosingsAdapter
from tests.fakes.protection_repository import ProtectionStore
from tests.fakes.reconciliation_alarm_notices import FakeReconciliationAlarmNoticeAdapter
from tests.fakes.reconciliation_repository import InMemoryReconciliationRepositoryAdapter
from tests.fakes.unattributable_notices import FakeUnattributableAssetNoticeAdapter
from tests.fakes.waiting_orders import WaitingOrderStore
from tests.fakes.watched_positions import InMemoryWatchedPositionsAdapter, WatchedPositionStore
from tests.support.activity import READ_AT, a_fill, a_position, account_readings, an_activity
from tests.support.closings import closing_readings
from tests.support.flows import a_configuration, a_flow

TENANT = TenantId(uuid4())
NUMBER = r"(?P<{}>-?\d+(?:,\d+)?)"


def amount(text: str) -> Decimal:
    return Decimal(text.replace(",", "."))


def step(text: str) -> parsers.StepParser:
    """A step whose {a}, {b}, {c} are numbers with a decimal comma and whose "{name}" are quoted words."""
    pattern = text
    for name in ("a", "b", "c"):
        pattern = pattern.replace("{" + name + "}", NUMBER.format(name))
    for name in ("account", "flow", "asset", "other", "reason", "status"):
        pattern = pattern.replace('"{' + name + '}"', f'"(?P<{name}>[^"]+)"')
    return parsers.re(f"^{pattern}$")


class AttributionBench:
    """The accounts of "anna" on the exchange, her flows, and what the platform recorded of them."""

    def __init__(self) -> None:
        self.store = FlowStore()
        self.accounts: dict[str, UUID] = {}
        self.exchange = FakeAccountActivityAdapter()
        self.orders = InMemoryPlatformOrdersAdapter()
        self.readings = InMemoryReconciliationRepositoryAdapter()
        self.closed = InMemoryClosedPositionsAdapter()
        self.closed_by_protection = InMemoryProtectionClosingsAdapter()
        flows = InMemoryFlowRepositoryAdapter(self.store, TENANT)
        self.ledger = InMemoryFlowLedgerAdapter()
        self.record = RecordAccountExecutionsUseCase(flows, self.exchange, self.orders, self.ledger, self.exchange)
        self.read_state = ReadFlowStateUseCase(
            flows,
            account_readings(self.exchange),
            self.ledger,
            OpenPositionRecords(
                InMemoryExitPlanRepositoryAdapter(ExitPlanStore(), TENANT),
                InMemoryFlowProtectionLevelsAdapter(ProtectionStore(), TENANT),
                InMemoryWatchedPositionsAdapter(WatchedPositionStore(), FlowStore(), TENANT),
                InMemoryFlowWaitingOrdersAdapter(WaitingOrderStore(), TENANT),
            ),
            closing_readings(TENANT),
        )
        self.thresholds = FakeAccountThresholdsAdapter({})
        self.alarm_notices = FakeReconciliationAlarmNoticeAdapter()
        alarms = ReconciliationAlarmPorts(self.thresholds, self.thresholds, self.alarm_notices)
        self.alerts = InMemoryAlertRepositoryAdapter({}, TENANT)
        self.reconcile = ReconcileAccountUseCase(
            flows,
            self.exchange,
            self.readings,
            self.closed,
            self.record,
            self.ledger,
            self.closed_by_protection,
            alarms,
            self.alerts,
        )
        self.position_notices = FakeUnattributableAssetNoticeAdapter()
        self.fill_notices = FakeUnattributableAssetNoticeAdapter()
        self.notify = NotifyUnattributableUseCase(
            self.thresholds, UnattributableNotices(self.position_notices, self.fill_notices)
        )
        self.closed_by_cycles: list[tuple[FlowId, str, CloseReason]] = []
        self.new_items: tuple[UnattributableItem, ...] = ()
        self.state: FlowState | None = None
        self.recomputed: FlowTotals | None = None

    def account(self, name: str, balance: Decimal = Decimal(1000)) -> UUID:
        if name not in self.accounts:
            self.accounts[name] = uuid4()
            self.thresholds.names[self.accounts[name]] = name
            self.exchange.activities[self.accounts[name]] = an_activity(balance=balance, available_margin=balance)
        return self.accounts[name]

    def add_flow(self, account: str, name: str, assets: tuple[str, ...], capital: Decimal = Decimal(100)) -> Flow:
        configuration = a_configuration(assets=assets, allocated_capital=capital)
        flow = a_flow(
            TENANT, name=name, status=FlowStatus.ACTIVE, account_id=self.account(account), configuration=configuration
        )
        self.store.flows.append(flow)
        return flow

    def flow(self, name: str) -> Flow:
        (flow,) = (flow for flow in self.store.flows if flow.name.value == name)
        return flow

    def activity_of(self, account_id: UUID) -> AccountActivity:
        return self.exchange.activities[account_id]

    def show(self, account_id: UUID, activity: AccountActivity) -> None:
        self.exchange.activities[account_id] = activity

    def extend(
        self,
        account_id: UUID,
        *,
        positions: tuple[AccountPosition, ...] = (),
        fills: tuple[Execution, ...] = (),
        movements: tuple[BalanceMovement, ...] = (),
    ) -> None:
        activity = self.activity_of(account_id)
        self.exchange.executions.setdefault(account_id, []).extend(fills)
        self.exchange.movements.setdefault(account_id, []).extend(movements)
        moved = sum((movement.amount for movement in movements), Decimal(0))
        self.show(
            account_id,
            replace(activity, balance=activity.balance + moved, positions=activity.positions + positions),
        )

    def record_executions(self, account_id: UUID) -> None:
        """What a past cycle of the account recorded in the ledger."""
        self.record.execute(RecordAccountExecutionsCommand(account_id))

    def previous_reading(
        self,
        account_id: UUID,
        open_assets: dict[str, frozenset[str]] | None = None,
        reference_balance: Decimal | None = None,
    ) -> None:
        assets = {self.flow(name).id: held for name, held in (open_assets or {}).items()}
        reading = AccountReading(account_id, READ_AT - timedelta(minutes=5), assets, reference_balance)
        self.readings.save_reading(reading)

    def hold(self, name: str, asset: str) -> None:
        """A long of one unit the flow opened with its own order: open on the exchange, in the ledger and at the last
        reading of the account."""
        flow = self.flow(name)
        account_id, order = flow.assigned_account_id, uuid4()
        self.orders.add(order, account_id, flow.id)
        opening = a_fill(asset, order, fill_id=f"{asset}-opening", executed_at=READ_AT - timedelta(minutes=30))
        self.extend(account_id, positions=(a_position(asset),), fills=(opening,))
        self.record_executions(account_id)
        self.previous_reading(account_id, {name: frozenset({asset})})

    def close(self, name: str, asset: str, order: UUID | None) -> None:
        """The long of the flow closes on the exchange with that order, or with one the platform did not send: the
        position is gone from the account and its execution is published."""
        account_id = self.flow(name).assigned_account_id
        closing = a_fill(
            asset,
            order,
            fill_id=f"{asset}-closing",
            size=Decimal(-1),
            start_position=Decimal(1),
            realized_pnl=Decimal(4),
            fee=Decimal("0.1"),
            executed_at=READ_AT - timedelta(minutes=1),
        )
        self.exchange.executions.setdefault(account_id, []).append(closing)
        activity = self.activity_of(account_id)
        held = tuple(position for position in activity.positions if position.asset != asset)
        self.show(account_id, replace(activity, positions=held))

    def close_by_cycle(self, name: str, asset: str) -> None:
        """A cycle of the flow closes its long with an order of the platform and records the closing in the history with
        the reason of the agent, as the cycle does when the exchange confirms the order (ADR 0055)."""
        flow, order = self.flow(name), uuid4()
        self.orders.add(order, flow.assigned_account_id, flow.id)
        self.close(name, asset, order)
        self.closed_by_cycles.append((flow.id, asset, CloseReason.AGENT))

    def reconcile_together(self, name: str) -> None:
        """The reconciliation at the end of the cycle has recorded the new executions of the account, and not saved its
        reading yet, when the periodic check reconciles the same account whole; then the first one goes on and finds
        the reading the second saved (Bug 825)."""
        self.record_executions(self.flow(name).assigned_account_id)
        self.run_cycle(name)
        self.run_cycle(name)

    def history(self, name: str) -> list[tuple[str, CloseReason]]:
        """The closings in the history of the flow, with the reason the history keeps (R1.7.2): those its cycles
        recorded and those the reconciliations found, every closing outside the platform as such."""
        flow_id = self.flow(name).id
        by_cycles = [(asset, reason) for owner, asset, reason in self.closed_by_cycles if owner == flow_id]
        outside = [
            (closing.asset, CloseReason.OUTSIDE_PLATFORM)
            for closing in self.closed.closed
            if closing.flow_id == flow_id
        ]
        by_protection = [
            (closing.asset, closing.reason)
            for closing in self.closed_by_protection.closed
            if closing.flow_id == flow_id
        ]
        return [*by_cycles, *outside, *by_protection]

    def consult(self, name: str) -> None:
        self.state = self.read_state.execute(ReadFlowStateCommand(self.flow(name).id))

    def run_cycle(self, name: str) -> None:
        """The reconciliation of a cycle, then the notices of the cases it found for the first time (R1.6.2)."""
        outcome = self.reconcile.execute(ReconcileAccountCommand(self.flow(name).id))
        self.new_items = outcome.new_items
        self.notify.execute(outcome.new_items)

    def consulted(self) -> FlowState:
        assert self.state is not None
        return self.state
