from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from autotrading.adapters.inbound.api.app import HealthReport, create_api
from autotrading.adapters.inbound.api.flow_state import FlowStateResponse
from autotrading.application.tenancy.resolve_tenant import ResolveTenantUseCase
from autotrading.domain.flows.asset_quota import AssetQuota
from autotrading.domain.flows.balance_comparison import BalanceComparison
from autotrading.domain.flows.capital_change import CapitalChange, CapitalChangeReason
from autotrading.domain.flows.consecutive_loss_limit import ConsecutiveLossLimit
from autotrading.domain.flows.cycle_record import CycleOutcome, CycleRecord
from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.exit_plan import ExitPlan
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.flow_results import FlowResults
from autotrading.domain.flows.flow_state import FlowState
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.ledger import FlowTotals
from autotrading.domain.flows.reconciliation_alarm import ReconciliationAlarm
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.flows.trailing_stop import TrailingStop
from autotrading.domain.flows.watched_position import WatchedPosition
from autotrading.domain.orders.client_order_id import ClientOrderId
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.flow_link import FlowLink
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.order import OrderOrigin, OrderSource
from autotrading.domain.orders.placed_protection import PlacedProtection
from autotrading.domain.orders.protection_kind import ProtectionKind
from autotrading.domain.orders.waiting_order import WaitingOrder
from tests.fakes.protection_repository import InMemoryProtectionRepositoryAdapter
from tests.support.activity import a_position, an_activity
from tests.support.closings import a_closing
from tests.support.flow_values import worth_now
from tests.support.flows import a_configuration, a_flow, account_id_of
from tests.support.identity_provider import IdentityProvider
from tests.support.platform import Platform
from tests.support.problems import reason_of

Client = Callable[[str], TestClient]
NOW = datetime(2026, 11, 14, 12, 0, tzinfo=UTC)


@pytest.fixture
def platform() -> Platform:
    return Platform()


@pytest.fixture
def client_of(platform: Platform) -> Client:
    provider = IdentityProvider()
    api = create_api(
        HealthReport("1.0.0", "dev"),
        ResolveTenantUseCase(platform.tenants),
        platform.for_tenant,
        provider.authentication(),
    )

    def client(user: str) -> TestClient:
        person = platform.directory.person(user)
        person.roles.add("Utente")
        return TestClient(api, headers={"Authorization": f"Bearer {provider.token_for(person)}"})

    return client


def flow_of(platform: Platform, user: str) -> Flow:
    account_id = account_id_of(platform, user)
    configuration = a_configuration(assets=("BTC",), allocated_capital=Decimal(500))
    flow = a_flow(platform.tenant_of(user), account_id=account_id, configuration=configuration)
    platform.flows.flows.append(flow)
    return flow


def test_the_state_of_a_flow_answers_its_attributed_values(client_of: Client, platform: Platform) -> None:
    anna = client_of("anna")
    flow = flow_of(platform, "anna")
    platform.ledger.totals[flow.id] = FlowTotals(flow.id, Decimal(40), Decimal(2))
    platform.account_activity.activities[flow.assigned_account_id] = an_activity(
        positions=(
            a_position(
                "BTC",
                margin=Decimal(100),
                unrealized_pnl=Decimal(12),
                size=Decimal("0.010"),
                leverage=3,
                entry_price=Decimal("60000.0"),
                mark_price=Decimal("61200.0"),
            ),
            a_position("ETH"),
        ),
    )

    response = anna.get(f"/flows/{flow.id.value}/state")

    assert response.status_code == 200
    assert response.json() == {
        "flow_id": str(flow.id.value),
        "currency": "USDC",
        "allocated_capital": "500",
        "available_liquidity": "438",
        "margin": "100",
        "unrealized_pnl": "12",
        "realized_pnl": "40",
        "fees": "2",
        "total_value": "550",
        "return_percent": "10",
        "positions": [
            {
                "asset": "BTC",
                "side": "long",
                "size": "0.01",
                "leverage": "3",
                "entry_price": "60000",
                "mark_price": "61200",
                "margin": "100",
                "unrealized_pnl": "12",
                "unrealized_pnl_percent": "12",
                "target_price": None,
                "stop_price": None,
                "invalidation": None,
                "max_profit_reached": None,
                "shared": False,
            }
        ],
        "summary": {
            "total_gain": "50",
            "total_gain_percent": "10.00",
            "period_gain": "0",
            "period_gain_percent": "0.00",
            "open_positions": 1,
            "failed_cycles": 0,
            "next_cycle_at": None,
        },
        "openings_suspension": None,
        "reopening_blocks": [],
        "waiting_orders": [],
    }


def test_the_state_of_a_flow_answers_its_results_in_the_period_asked_for(client_of: Client, platform: Platform) -> None:
    anna = client_of("anna")
    flow = flow_of(platform, "anna")
    platform.account_activity.activities[flow.assigned_account_id] = an_activity()
    platform.now = NOW
    platform.cycles.record(CycleRecord(flow.id.value, NOW - timedelta(days=8), CycleOutcome.FAILED))
    platform.cycles.record(CycleRecord(flow.id.value, NOW - timedelta(days=2), CycleOutcome.FAILED))
    platform.cycles.record(CycleRecord(flow.id.value, NOW - timedelta(days=1), CycleOutcome.FAILED))
    for days_ago, equity in ((8, "490"), (6, "500"), (1, "502")):
        planned_at = NOW - timedelta(days=days_ago)
        platform.equity_snapshots.snapshots[platform.tenant_of("anna"), flow.id.value, planned_at] = EquitySnapshot(
            flow.id.value, planned_at, Decimal(500), Decimal(equity) - Decimal(500), Decimal(0), Decimal(0), Decimal(0)
        )
    worth_now(platform, flow, Decimal(502))

    summary = anna.get(f"/flows/{flow.id.value}/state?period=7d").json()["summary"]

    assert (summary["period_gain"], summary["period_gain_percent"], summary["failed_cycles"]) == ("2", "0.40", 2)


def test_the_state_of_an_active_flow_answers_when_its_next_cycle_falls(client_of: Client, platform: Platform) -> None:
    anna = client_of("anna")
    flow = replace(flow_of(platform, "anna"), status=FlowStatus.ACTIVE)
    platform.flows.flows[-1] = flow
    platform.flows.anchors[flow.id] = NOW - timedelta(minutes=5)
    platform.account_activity.activities[flow.assigned_account_id] = an_activity()
    platform.now = NOW

    summary = anna.get(f"/flows/{flow.id.value}/state?period=7d").json()["summary"]

    assert summary["next_cycle_at"] == "2026-11-14T12:10:00Z"


def test_the_state_of_a_flow_refuses_a_period_the_user_cannot_have_meant(client_of: Client, platform: Platform) -> None:
    flow = flow_of(platform, "anna")

    response = client_of("anna").get(f"/flows/{flow.id.value}/state?period=1y")

    assert (response.status_code, reason_of(response)) == (
        400,
        {"detail": "periodo non valido: scegliere tra 30m, 1h, 6h, 12h, 24h, 7d, 30d, all, range"},
    )


def test_a_position_without_margin_answers_no_pnl_percent(client_of: Client, platform: Platform) -> None:
    anna = client_of("anna")
    flow = flow_of(platform, "anna")
    platform.account_activity.activities[flow.assigned_account_id] = an_activity(positions=(a_position("BTC"),))

    [position] = anna.get(f"/flows/{flow.id.value}/state").json()["positions"]

    assert position["unrealized_pnl_percent"] is None


def test_a_position_answers_its_exit_plan_in_force(client_of: Client, platform: Platform) -> None:
    anna = client_of("anna")
    flow = flow_of(platform, "anna")
    platform.account_activity.activities[flow.assigned_account_id] = an_activity(positions=(a_position("BTC"),))
    platform.exit_plans.plans[platform.tenant_of("anna"), flow.id, "BTC"] = ExitPlan(
        Decimal("63000.0"), Decimal(58500), "chiusura a 4 ore sotto 59000"
    )
    # The stop and the target in force are those the platform placed on the exchange (R5.5.3).
    protections = InMemoryProtectionRepositoryAdapter(platform.protections, platform.tenant_of("anna"))
    for kind, price in ((ProtectionKind.STOP_LOSS, Decimal(58500)), (ProtectionKind.TAKE_PROFIT, Decimal("63000.0"))):
        protections.add(
            PlacedProtection(flow.assigned_account_id, flow.id.value, "BTC", kind, price, "1", ClientOrderId.new())
        )

    [position] = anna.get(f"/flows/{flow.id.value}/state").json()["positions"]

    assert (position["target_price"], position["stop_price"], position["invalidation"]) == (
        "63000",
        "58500",
        "chiusura a 4 ore sotto 59000",
    )


def test_a_position_whose_stop_follows_the_price_answers_the_largest_profit_it_reached(
    client_of: Client, platform: Platform
) -> None:
    # R5.5.1, ADR massimo-profitto-raggiunto-nello-stato-della-posizione.
    anna = client_of("anna")
    flow = flow_of(platform, "anna")
    following = replace(flow, configuration=replace(flow.configuration, trailing_stop=TrailingStop(Decimal(2))))
    platform.flows.flows[platform.flows.flows.index(flow)] = following
    platform.account_activity.activities[flow.assigned_account_id] = an_activity(positions=(a_position("BTC"),))
    watched = WatchedPosition("BTC", NOW, Decimal(63000), Decimal("30.50"))
    platform.watched_positions.positions[platform.tenant_of("anna"), flow.id, "BTC"] = watched

    [position] = anna.get(f"/flows/{flow.id.value}/state").json()["positions"]

    assert position["max_profit_reached"] == "30.5"


def test_the_position_on_an_asset_shared_with_another_flow_says_so(client_of: Client, platform: Platform) -> None:
    anna = client_of("anna")
    flow, other = flow_of(platform, "anna"), flow_of(platform, "anna")
    for sharing in (flow, other):
        platform.flows.flows[platform.flows.flows.index(sharing)] = replace(sharing, status=FlowStatus.ACTIVE)
    platform.account_activity.activities[flow.assigned_account_id] = an_activity(positions=(a_position("BTC"),))
    platform.ledger.quotas[flow.assigned_account_id] = (AssetQuota(flow.id, "BTC", Decimal(1), Decimal(100), 1),)

    [position] = anna.get(f"/flows/{flow.id.value}/state").json()["positions"]

    assert (position["shared"], position["size"]) == (True, "1")


def test_a_flow_of_another_tenant_is_not_found(client_of: Client, platform: Platform) -> None:
    theirs = flow_of(platform, "bruno")

    response = client_of("anna").get(f"/flows/{theirs.id.value}/state")

    assert (response.status_code, reason_of(response)) == (404, {"detail": "flusso non trovato"})


def test_an_exchange_that_cannot_be_read_answers_unavailable(client_of: Client, platform: Platform) -> None:
    anna = client_of("anna")
    flow = flow_of(platform, "anna")
    platform.account_activity.activities[flow.assigned_account_id] = an_activity()
    platform.account_activity.reachable = False

    response = anna.get(f"/flows/{flow.id.value}/state")

    assert (response.status_code, reason_of(response)) == (503, {"detail": "exchange non raggiungibile, riprovare"})


def test_the_return_is_compounded_across_the_changes_of_the_capital(client_of: Client, platform: Platform) -> None:
    # ADR rendimento-composto-tra-le-variazioni-di-capitale: a cash-out at 1100 leaves 10%, then 1050 makes it 15.50%.
    anna = client_of("anna")
    flow = flow_of(platform, "anna")
    capital = flow.configuration.assigned_capital
    platform.account_activity.activities[flow.assigned_account_id] = an_activity()
    platform.ledger.totals[flow.id] = FlowTotals(flow.id, capital * Decimal("0.15"))
    cash_out = CapitalChange(
        flow.id,
        datetime(2026, 11, 16, 10, 0, tzinfo=UTC),
        capital,
        capital,
        platform.user_id_of("anna"),
        CapitalChangeReason.CASH_OUT,
        capital / 10,
        value_before=capital * Decimal("1.1"),
        cashed_profit=capital / 10,
    )
    platform.flows.capital_changes[flow.id] = [cash_out]

    state = anna.get(f"/flows/{flow.id.value}/state").json()

    assert (state["return_percent"], state["summary"]["total_gain_percent"]) == ("15.5", "15.50")


def test_a_state_without_capital_answers_no_return() -> None:
    state = FlowState(FlowId.new(), "USDC", Decimal(0), (), Decimal(5), Decimal(0), Decimal(0))

    assert FlowStateResponse.of(FlowResults(state, Decimal(0), 0)).return_percent is None


def test_the_state_of_a_flow_tells_why_its_openings_are_suspended(client_of: Client, platform: Platform) -> None:
    anna = client_of("anna")
    flow = flow_of(platform, "anna")
    platform.account_activity.activities[flow.assigned_account_id] = an_activity()
    comparison = BalanceComparison(Decimal(1000), Decimal(980), NOW)
    platform.readings.open(ReconciliationAlarm.of(flow.assigned_account_id, comparison))

    state = anna.get(f"/flows/{flow.id.value}/state").json()

    assert state["openings_suspension"] == {
        "reason": "allarme di riconciliazione sul conto test-1",
        "suspended_at": "2026-11-14T12:00:00Z",
        "cause": "riconciliazione",
        "resumable": False,
    }


def test_the_state_of_a_flow_tells_the_reopenings_its_consecutive_losses_stop(
    client_of: Client, platform: Platform
) -> None:
    # R5.5.2, ADR controllo-delle-riaperture-dopo-perdite-consecutive.
    anna = client_of("anna")
    flow = flow_of(platform, "anna")
    limited = replace(
        flow, configuration=replace(flow.configuration, consecutive_loss_limit=ConsecutiveLossLimit(2, 24, 120))
    )
    platform.flows.flows[platform.flows.flows.index(flow)] = limited
    platform.account_activity.activities[flow.assigned_account_id] = an_activity()
    platform.now = NOW
    platform.closed_positions.positions += [
        a_closing(
            TradeSide.SHORT,
            "BTC",
            NOW - timedelta(minutes=minutes),
            Decimal(-3),
            tenant_id=flow.tenant_id,
            flow_id=flow.id,
        )
        for minutes in (60, 30)
    ]

    state = anna.get(f"/flows/{flow.id.value}/state").json()

    assert state["reopening_blocks"] == [
        {
            "side": "short",
            "asset": "BTC",
            "consecutive_losses": 2,
            "until": "2026-11-14T13:30:00Z",
            "text": "riaperture short su BTC ferme fino alle 13:30: 2 perdite consecutive",
        }
    ]


def test_the_state_of_a_flow_without_the_limit_has_no_stopped_reopenings(client_of: Client, platform: Platform) -> None:
    anna = client_of("anna")
    flow = flow_of(platform, "anna")
    platform.account_activity.activities[flow.assigned_account_id] = an_activity()

    assert anna.get(f"/flows/{flow.id.value}/state").json()["reopening_blocks"] == []


def test_the_state_of_a_flow_lists_its_orders_waiting_and_commits_the_margin_of_the_openings(
    client_of: Client, platform: Platform
) -> None:
    # R1.5.6, ADR ordine-a-limite-in-attesa-registrato-dalla-piattaforma.
    anna = client_of("anna")
    flow = flow_of(platform, "anna")
    platform.account_activity.activities[flow.assigned_account_id] = an_activity()
    source = OrderSource(OrderOrigin.FLOW, flow=FlowLink(flow.id.value, NOW, "BTC"))
    opening = LimitOrder("BTC", Direction.LONG, Decimal("0.002"), Decimal(90000))
    closing = LimitOrder("ETH", Direction.LONG, Decimal("0.5"), Decimal(3000), reduce_only=True)
    account_id, expiry = flow.assigned_account_id, NOW + timedelta(minutes=240)
    platform.waiting_orders.orders += [
        (flow.tenant_id, WaitingOrder(account_id, source, 2, opening, expiry, filled_size=Decimal("0.001"))),
        (flow.tenant_id, WaitingOrder(account_id, source, 2, closing, expiry)),
    ]

    state = anna.get(f"/flows/{flow.id.value}/state").json()

    assert state["waiting_orders"] == [
        {
            "asset": "BTC",
            "side": "acquisto",
            "kind": "apertura",
            "price": "90000",
            "size": "0.002",
            "filled_size": "0.001",
            "expires_at": "2026-11-14T16:00:00Z",
        },
        {
            "asset": "ETH",
            "side": "vendita",
            "kind": "chiusura",
            "price": "3000",
            "size": "0.5",
            "filled_size": "0",
            "expires_at": "2026-11-14T16:00:00Z",
        },
    ]
    assert state["available_liquidity"] == "455"


def test_the_state_of_a_flow_with_nothing_waiting_lists_no_order(client_of: Client, platform: Platform) -> None:
    anna = client_of("anna")
    flow = flow_of(platform, "anna")
    platform.account_activity.activities[flow.assigned_account_id] = an_activity()

    assert anna.get(f"/flows/{flow.id.value}/state").json()["waiting_orders"] == []
