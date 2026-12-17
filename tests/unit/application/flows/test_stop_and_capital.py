import logging
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from autotrading.application.flows.change_allocated_capital import (
    ChangeAllocatedCapitalCommand,
    ChangeAllocatedCapitalUseCase,
)
from autotrading.application.flows.close_flow_positions import CloseFlowPositionsUseCase, ClosingPorts
from autotrading.application.flows.errors import FlowExchangeUnavailableError, FlowNotFoundError
from autotrading.application.flows.ports import OpenPositionRecords, PositionToClose
from autotrading.application.flows.read_flow_state import ReadFlowStateUseCase
from autotrading.application.flows.stop_flow import StopFlowCommand, StopFlowUseCase
from autotrading.domain.flows.capital_change import CapitalChange, CapitalChangeReason
from autotrading.domain.flows.closed_position import ClosedPosition, CloseReason, PositionEnd
from autotrading.domain.flows.errors import (
    ArchivedFlowNotModifiableError,
    CapitalAboveAvailableCapitalError,
    CapitalBelowFlowMinimumError,
    FlowCommandNotAllowedError,
)
from autotrading.domain.flows.exit_plan import ExitPlan
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.stop_outcome import (
    ClosingFill,
    PositionLeftOpen,
    PositionOpening,
    StopOutcome,
)
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.notifications.alert import AlertCause, AlertState
from autotrading.domain.tenancy.tenant_id import TenantId
from autotrading.domain.tenancy.user_id import UserId
from tests.fakes.account_activity import FakeAccountActivityAdapter
from tests.fakes.alert_repository import InMemoryAlertRepositoryAdapter
from tests.fakes.closed_position_repository import ClosedPositionStore, InMemoryClosedPositionRepositoryAdapter
from tests.fakes.exit_plan_repository import ExitPlanStore, InMemoryExitPlanRepositoryAdapter
from tests.fakes.flow_account import FakeFlowAccountAdapter
from tests.fakes.flow_ledger import InMemoryFlowLedgerAdapter
from tests.fakes.flow_protection_levels import InMemoryFlowProtectionLevelsAdapter
from tests.fakes.flow_repository import FlowStore, InMemoryFlowRepositoryAdapter
from tests.fakes.flow_waiting_orders import InMemoryFlowWaitingOrdersAdapter
from tests.fakes.position_closed_notices import FakePositionClosedNoticeAdapter
from tests.fakes.protection_repository import ProtectionStore
from tests.fakes.waiting_order_runs import FakeWaitingOrdersAdapter
from tests.fakes.waiting_orders import WaitingOrderStore
from tests.fakes.watched_positions import InMemoryWatchedPositionsAdapter, WatchedPositionStore
from tests.support.activity import a_fill, a_position, account_readings, an_activity
from tests.support.closings import closing_readings
from tests.support.flows import a_configuration, a_flow
from tests.support.position_closings import NOTHING_TO_CLOSE, ClosingAnswer, closed_by, refused

USER = UserId("oid-anna")
OPENED = datetime(2026, 11, 12, 8, 0, tzinfo=UTC)
FILL = ClosingFill(Decimal(102000), datetime(2026, 11, 12, 9, 45, tzinfo=UTC), Decimal("0.05"))
OPENING = PositionOpening(TradeSide.LONG, 2, Decimal(50), PositionEnd(Decimal(100000), OPENED, OPENED), Decimal("0.03"))
NOW = datetime(2026, 11, 12, 9, 30, tzinfo=UTC)


class ScriptedPositions:
    """Closes or refuses the positions the test decides, records every call in order with the cycles."""

    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.refusals: dict[str, str] = {}
        self.none_open: set[str] = set()

    def execute(self, position: PositionToClose) -> ClosingAnswer:
        account_id, asset, user_id = position.account_id, position.asset, position.user_id
        self.events.append(f"close {asset} {account_id} {user_id.value}")
        if asset in self.none_open:
            return NOTHING_TO_CLOSE
        if asset in self.refusals:
            return refused(self.refusals[asset])
        return closed_by(FILL)


class RecordingCycles:
    """Records each wait, with the status the flow had saved by then."""

    def __init__(self, events: list[str], repository: InMemoryFlowRepositoryAdapter) -> None:
        self.events = events
        self._repository = repository

    def wait_until_finished(self, flow_id: FlowId) -> None:
        self.events.append(f"wait {flow_id.value} {self._repository.get(flow_id).status.value}")


class ScriptedOpenings:
    def __init__(self) -> None:
        self.openings: dict[tuple[FlowId, str], PositionOpening] = {}

    def last_opening(self, flow_id: FlowId, asset: str) -> PositionOpening | None:
        return self.openings.get((flow_id, asset))


class Flows:
    def __init__(self) -> None:
        self.tenant_id = TenantId.new()
        self.store = FlowStore()
        self.repository = InMemoryFlowRepositoryAdapter(self.store, self.tenant_id)
        self.events: list[str] = []
        self.positions = ScriptedPositions(self.events)
        self.activity = FakeAccountActivityAdapter()
        self.ledger = InMemoryFlowLedgerAdapter()
        self.accounts = FakeFlowAccountAdapter(self.activity, self.ledger)
        self.account_id = uuid4()
        self.accounts.add(self.account_id, Decimal(1000))
        self.openings = ScriptedOpenings()
        self.closed = ClosedPositionStore()
        self.notices = FakePositionClosedNoticeAdapter()
        self.exit_plans = InMemoryExitPlanRepositoryAdapter(ExitPlanStore(), self.tenant_id)
        self.alerts = InMemoryAlertRepositoryAdapter({}, self.tenant_id)
        self.stop = StopFlowUseCase(
            self.repository,
            CloseFlowPositionsUseCase(
                ClosingPorts(
                    RecordingCycles(self.events, self.repository),
                    self.positions,
                    self.openings,
                    InMemoryClosedPositionRepositoryAdapter(self.closed, self.tenant_id),
                    self.notices,
                    self.exit_plans,
                    FakeWaitingOrdersAdapter(self.events),
                )
            ),
            self.alerts,
        )
        self.change_capital = ChangeAllocatedCapitalUseCase(
            self.repository,
            self.accounts.ports(),
            ReadFlowStateUseCase(
                self.repository,
                account_readings(self.activity),
                self.ledger,
                OpenPositionRecords(
                    self.exit_plans,
                    InMemoryFlowProtectionLevelsAdapter(ProtectionStore(), self.tenant_id),
                    InMemoryWatchedPositionsAdapter(WatchedPositionStore(), FlowStore(), self.tenant_id),
                    InMemoryFlowWaitingOrdersAdapter(WaitingOrderStore(), self.tenant_id),
                ),
                closing_readings(self.tenant_id),
            ),
            lambda: NOW,
        )

    def changes_of(self, flow: Flow) -> tuple[CapitalChange, ...]:
        return tuple(self.store.capital_changes.get(flow.id, []))

    def held(self, margin: str, *, asset: str = "BTC") -> None:
        reading = self.activity.activities.get(self.account_id, an_activity())
        position = a_position(asset, margin=Decimal(margin))
        self.activity.activities[self.account_id] = replace(reading, positions=(*reading.positions, position))

    def realized(self, flow: Flow, pnl: str, fees: str, *, asset: str = "BTC") -> None:
        order_id = uuid4()
        fill = a_fill(asset, order_id, realized_pnl=Decimal(pnl), fee=Decimal(fees), fill_id=str(order_id))
        self.ledger.add(self.account_id, flow.id, fill)

    def saved(
        self,
        name: str = "alfa",
        status: FlowStatus = FlowStatus.ACTIVE,
        assets: tuple[str, ...] = ("BTC", "ETH"),
        capital: Decimal = Decimal(400),
    ) -> Flow:
        configuration = a_configuration(assets=assets, allocated_capital=capital)
        flow = a_flow(self.tenant_id, name=name, status=status, account_id=self.account_id, configuration=configuration)
        self.repository.add(flow)
        return flow


@pytest.fixture
def flows() -> Flows:
    return Flows()


@pytest.mark.parametrize("status", [FlowStatus.ACTIVE, FlowStatus.PAUSED])
def test_a_stop_saves_the_flow_stopped_waits_for_its_cycle_then_closes_each_asset(
    flows: Flows, status: FlowStatus
) -> None:
    flow = flows.saved(status=status)

    outcome = flows.stop.execute(StopFlowCommand(flow.id, USER))

    assert outcome == StopOutcome(replace(flow, status=FlowStatus.STOPPED), ())
    # The orders at limit still waiting are cancelled once the cycle ended and before the positions close (ADR
    # ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti).
    assert flows.events == [
        f"wait {flow.id.value} fermo",
        "ordini in attesa: annulla",
        f"close BTC {flows.account_id} oid-anna",
        f"close ETH {flows.account_id} oid-anna",
    ]


def test_a_stop_resolves_the_alert_of_the_pause(flows: Flows) -> None:
    flow = flows.saved(status=FlowStatus.PAUSED)
    alert_id = flows.alerts.open(AlertCause.flow_paused(flow.id.value, "alfa", "credito esaurito"))

    flows.stop.execute(StopFlowCommand(flow.id, USER))

    assert flows.alerts.get(alert_id).state is AlertState.RESOLVED


def test_a_closing_refused_leaves_the_flow_stopped_with_the_position_in_the_outcome(flows: Flows) -> None:
    flow = flows.saved()
    flows.positions.refusals["ETH"] = "Order rejected"

    outcome = flows.stop.execute(StopFlowCommand(flow.id, USER))

    assert outcome.left_open == (PositionLeftOpen("ETH", "Order rejected"),)
    assert flows.repository.get(flow.id).status == FlowStatus.STOPPED
    assert len(flows.events) == 4


@pytest.mark.parametrize("status", [FlowStatus.STOPPED, FlowStatus.ARCHIVED])
def test_a_flow_not_operating_is_not_stopped_and_nothing_is_closed(flows: Flows, status: FlowStatus) -> None:
    flow = flows.saved(status=status)

    with pytest.raises(FlowCommandNotAllowedError):
        flows.stop.execute(StopFlowCommand(flow.id, USER))

    assert flows.events == []
    assert flows.repository.get(flow.id).status == status


def test_a_flow_of_another_tenant_is_not_found_and_not_stopped(flows: Flows) -> None:
    theirs = a_flow(TenantId.new(), status=FlowStatus.ACTIVE)
    flows.store.flows.append(theirs)

    with pytest.raises(FlowNotFoundError):
        flows.stop.execute(StopFlowCommand(theirs.id, USER))

    assert flows.events == []


def test_the_stop_is_recorded_with_the_positions_left_open(flows: Flows, caplog: pytest.LogCaptureFixture) -> None:
    flow = flows.saved()
    flows.positions.refusals["BTC"] = "rifiuto"

    with caplog.at_level(logging.INFO, logger="autotrading.flows"):
        flows.stop.execute(StopFlowCommand(flow.id, USER))

    (record,) = [record for record in caplog.records if record.getMessage() == "flusso fermato"]
    assert (record.getMessage(), record.__dict__["flow_id"], record.__dict__["left_open"]) == (
        "flusso fermato",
        str(flow.id.value),
        ["BTC"],
    )


def test_a_raise_within_the_free_capital_becomes_the_next_version_and_its_change_is_recorded(flows: Flows) -> None:
    flow = flows.saved(status=FlowStatus.STOPPED)
    flows.saved(name="beta", assets=("SOL",), capital=Decimal(100))

    changed = flows.change_capital.execute(ChangeAllocatedCapitalCommand(flow.id, Decimal(900), USER))

    assert changed.configuration == replace(flow.configuration, version=2, allocated_capital=Decimal(900))
    assert flows.repository.get(flow.id) == changed
    assert flows.changes_of(flow) == (
        CapitalChange(
            flow.id,
            NOW,
            Decimal(400),
            Decimal(900),
            USER,
            CapitalChangeReason.INCREASE,
            Decimal(500),
            value_before=Decimal(400),
        ),
    )


def test_a_raise_beyond_the_capital_available_is_refused_and_nothing_changes(flows: Flows) -> None:
    flow = flows.saved()
    flows.saved(name="beta", assets=("SOL",), capital=Decimal(100))

    with pytest.raises(CapitalAboveAvailableCapitalError) as raised:
        flows.change_capital.execute(ChangeAllocatedCapitalCommand(flow.id, Decimal(901), USER))

    assert raised.value.available == "900 USDC"
    assert flows.repository.get(flow.id) == flow
    assert flows.changes_of(flow) == ()


def test_a_reduction_is_checked_against_the_margin_the_exchange_declares_for_the_flow(flows: Flows) -> None:
    flow = flows.saved()
    flows.held("150")
    flows.held("500", asset="SOL")

    changed = flows.change_capital.execute(ChangeAllocatedCapitalCommand(flow.id, Decimal(150), USER))

    assert changed.configuration.allocated_capital == Decimal(150)
    assert flows.activity.read == [flows.account_id]


def test_a_reduction_below_the_committed_margin_is_refused(flows: Flows) -> None:
    flow = flows.saved()
    flows.held("150")

    with pytest.raises(CapitalBelowFlowMinimumError) as raised:
        flows.change_capital.execute(ChangeAllocatedCapitalCommand(flow.id, Decimal(149), USER))

    assert raised.value.minimum == "150 USDC"
    assert flows.repository.get(flow.id) == flow


def test_a_reduction_covers_what_the_flow_lost_and_paid_but_not_what_another_flow_did(flows: Flows) -> None:
    flow = flows.saved()
    other = flows.saved(name="beta", assets=("SOL",), capital=Decimal(100))
    flows.held("150")
    flows.realized(flow, "-200", "10")
    flows.realized(other, "-90", "5", asset="SOL")

    with pytest.raises(CapitalBelowFlowMinimumError) as raised:
        flows.change_capital.execute(ChangeAllocatedCapitalCommand(flow.id, Decimal("359.99"), USER))

    assert raised.value.minimum == "360 USDC"
    assert flows.change_capital.execute(ChangeAllocatedCapitalCommand(flow.id, Decimal(360), USER))


def test_a_reading_that_cannot_be_made_refuses_the_reduction(flows: Flows) -> None:
    flow = flows.saved()
    flows.activity.reachable = False

    with pytest.raises(FlowExchangeUnavailableError):
        flows.change_capital.execute(ChangeAllocatedCapitalCommand(flow.id, Decimal(100), USER))

    assert flows.repository.get(flow.id) == flow


def test_the_same_capital_changes_nothing_and_reads_nothing(flows: Flows) -> None:
    flow = flows.saved()
    flows.accounts.reachable = False

    assert flows.change_capital.execute(ChangeAllocatedCapitalCommand(flow.id, Decimal("400.00"), USER)) == flow
    assert flows.store.versions[flow.id] == [flow.configuration]
    assert flows.activity.read == []


def test_an_archived_flow_keeps_its_capital_before_anything_is_read(flows: Flows) -> None:
    flow = flows.saved(status=FlowStatus.ARCHIVED)
    flows.accounts.reachable = False
    flows.activity.reachable = False

    with pytest.raises(ArchivedFlowNotModifiableError):
        flows.change_capital.execute(ChangeAllocatedCapitalCommand(flow.id, Decimal(400), USER))


def test_the_change_is_recorded_with_the_new_version(flows: Flows, caplog: pytest.LogCaptureFixture) -> None:
    flow = flows.saved()

    with caplog.at_level(logging.INFO, logger="autotrading.flows"):
        flows.change_capital.execute(ChangeAllocatedCapitalCommand(flow.id, Decimal(500), USER))

    (record,) = caplog.records
    assert (record.getMessage(), record.__dict__["flow_id"], record.__dict__["version"]) == (
        "capitale allocato cambiato",
        str(flow.id.value),
        2,
    )


@pytest.mark.parametrize("reason", [CloseReason.FLOW_STOP, CloseReason.ACCOUNT_REMOVAL])
def test_each_position_closed_enters_the_history_with_the_reason_of_the_stop(flows: Flows, reason: CloseReason) -> None:
    flow = flows.saved(assets=("BTC", "ETH", "SOL"))
    flows.openings.openings[flow.id, "BTC"] = OPENING
    flows.openings.openings[flow.id, "SOL"] = OPENING
    flows.positions.none_open.add("SOL")

    flows.stop.execute(StopFlowCommand(flow.id, USER, reason))

    assert flows.closed.positions == [
        ClosedPosition(
            tenant_id=flows.tenant_id,
            flow_id=flow.id,
            asset="BTC",
            side=TradeSide.LONG,
            leverage=2,
            margin=Decimal(50),
            opening=PositionEnd(Decimal(100000), OPENED, OPENED),
            closing=PositionEnd(Decimal(102000), FILL.at),
            fees=Decimal("0.08"),
            reason=reason,
        )
    ]
    (position,) = flows.closed.positions
    assert flows.notices.told == [(flow.name.value, "BTC", position.pnl, reason.value)]


def test_a_stop_closes_for_the_stop_of_the_flow_unless_told_otherwise(flows: Flows) -> None:
    flow = flows.saved(assets=("BTC",))
    flows.openings.openings[flow.id, "BTC"] = OPENING

    flows.stop.execute(StopFlowCommand(flow.id, USER))

    assert [position.reason for position in flows.closed.positions] == [CloseReason.FLOW_STOP]


def test_a_position_the_flow_never_opened_is_closed_without_history(
    flows: Flows, caplog: pytest.LogCaptureFixture
) -> None:
    flow = flows.saved(assets=("BTC",))

    with caplog.at_level(logging.WARNING, logger="autotrading.flows"):
        outcome = flows.stop.execute(StopFlowCommand(flow.id, USER))

    assert (outcome.left_open, flows.closed.positions) == ((), [])
    (record,) = [record for record in caplog.records if record.levelno == logging.WARNING]
    assert (record.getMessage(), record.__dict__["flow_id"], record.__dict__["asset"]) == (
        "posizione chiusa senza apertura del flusso",
        str(flow.id.value),
        "BTC",
    )


def test_a_refusal_without_a_reason_is_still_a_position_left_open(flows: Flows) -> None:
    flow = flows.saved(assets=("BTC",))
    flows.positions.refusals["BTC"] = ""

    assert flows.stop.execute(StopFlowCommand(flow.id, USER)).left_open == (PositionLeftOpen("BTC", ""),)


def test_a_stop_ends_the_exit_plan_of_each_position_it_closes(flows: Flows) -> None:
    flow = flows.saved(assets=("BTC", "ETH", "SOL"))
    plan = ExitPlan(Decimal(110000), Decimal(95000), "chiusura sotto 97000")
    for asset in ("BTC", "ETH", "SOL"):
        flows.exit_plans.save(flow.id, asset, plan)
    flows.openings.openings[flow.id, "BTC"] = OPENING
    flows.positions.refusals["ETH"] = "Order rejected"

    flows.stop.execute(StopFlowCommand(flow.id, USER))

    assert flows.exit_plans.current(flow.id, "BTC") is None
    assert flows.exit_plans.current(flow.id, "ETH") == plan
    assert flows.exit_plans.current(flow.id, "SOL") is None
