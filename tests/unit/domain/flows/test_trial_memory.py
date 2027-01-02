"""The memory of the agent in a trial: only what the trial decided and did (R4.2.1)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from autotrading.domain.flows.closed_position import ClosedPosition, CloseReason, PositionEnd
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.recorded_decision import DecisionAction, RecordedDecision
from autotrading.domain.flows.statistics_period import TimeWindow
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.flows.trial_memory import ExecutedPrices, TrialMemory
from autotrading.domain.tenancy.tenant_id import TenantId

FIRST = datetime(2026, 10, 1, tzinfo=UTC)
HOUR = timedelta(hours=1)
FLOW, TENANT = uuid4(), TenantId.new()
EVERY = frozenset(DecisionAction)
ALL = TimeWindow(None, None)


def decision(asset: str, action: str) -> RecordedDecision:
    return RecordedDecision.named(asset, action, "long" if action == "apri" else None, None, "perché")


def closed(asset: str, opened: datetime, at: datetime) -> ClosedPosition:
    return ClosedPosition(
        TENANT,
        FlowId(FLOW),
        asset,
        TradeSide.LONG,
        1,
        Decimal(100),
        PositionEnd(Decimal(10), opened, opened),
        PositionEnd(Decimal(11), at),
        Decimal(1),
        CloseReason.AGENT,
        Decimal(5),
    )


def memory(positions: tuple[ClosedPosition, ...] = (), prices: ExecutedPrices | None = None) -> TrialMemory:
    return TrialMemory(lambda: positions, lambda: prices or {})


def test_a_trial_starts_with_no_memory() -> None:
    assert memory().past_decisions(FLOW, ALL, EVERY) == []
    assert memory().closed_within(FlowId(FLOW), ALL) == []


def test_an_opening_keeps_its_price_and_whether_it_is_still_open() -> None:
    trial = memory(prices={(FIRST, "BTC"): Decimal(10)})
    trial.remember(FIRST, (decision("BTC", "apri"),))

    [past] = trial.past_decisions(FLOW, ALL, EVERY)

    assert (past.planned_at, past.price, past.position_open, past.opened_at, past.closed_at, past.realized_pnl) == (
        FIRST,
        Decimal(10),
        True,
        FIRST,
        None,
        None,
    )


def test_an_opening_closed_since_carries_the_pnl_and_how_it_closed() -> None:
    position = closed("BTC", FIRST, FIRST + HOUR)
    trial = memory((position,), {(FIRST, "BTC"): Decimal(10)})
    trial.remember(FIRST, (decision("BTC", "apri"),))

    [past] = trial.past_decisions(FLOW, ALL, EVERY)

    assert (past.realized_pnl, past.position_open, past.closed_by, past.closed_at) == (
        position.net_pnl,
        False,
        CloseReason.AGENT,
        FIRST + HOUR,
    )


def test_a_closing_carries_the_pnl_of_the_position_it_closed_newest_first() -> None:
    position = closed("BTC", FIRST, FIRST + HOUR)
    trial = memory((position,))
    trial.remember(FIRST, (decision("ETH", "mantieni"),))
    trial.remember(FIRST + HOUR, (decision("BTC", "chiudi"),))

    latest, first = trial.past_decisions(FLOW, ALL, EVERY)

    assert (latest.planned_at, latest.realized_pnl) == (FIRST + HOUR, position.net_pnl)
    assert (first.realized_pnl, first.price) == (None, None)


def test_only_the_window_and_the_actions_asked_are_remembered() -> None:
    trial = memory((closed("BTC", FIRST, FIRST + HOUR),))
    trial.remember(FIRST, (decision("BTC", "apri"), decision("ETH", "mantieni")))
    later = TimeWindow(FIRST + HOUR, None)

    assert trial.past_decisions(FLOW, later, EVERY) == []
    assert len(trial.past_decisions(FLOW, ALL, frozenset({DecisionAction.OPEN}))) == 1
    assert len(trial.closed_within(FlowId(FLOW), later)) == 1
    assert trial.closed_within(FlowId(FLOW), TimeWindow(FIRST + 2 * HOUR, None)) == []
