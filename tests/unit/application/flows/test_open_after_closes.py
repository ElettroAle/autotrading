"""The second step of a cycle whose openings wait for its closes: the openings checked on the state of the flow after
the closes and sent (R1.4.10, ADR inversione-in-due-passi-nel-ciclo, ADR
aperture-controllate-dopo-le-chiusure-del-ciclo).
"""

from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

import pytest

from autotrading.application.flows.check_risk import CheckRiskUseCase
from autotrading.application.flows.open_after_closes import OpenAfterClosesUseCase
from autotrading.application.flows.ports import ExecutionsAfterCloses, RiskReview
from autotrading.application.flows.read_cycle_flow import ReadCycleFlowCommand
from autotrading.application.flows.record_account_executions import RecordAccountExecutionsCommand
from autotrading.domain.errors import AutotradingError
from autotrading.domain.flows.account_activity import AccountPosition
from autotrading.domain.flows.cycle_account import CycleAccount, CyclePosition
from autotrading.domain.flows.cycle_flow import CycleFlow
from autotrading.domain.flows.cycle_order import CycleOrder
from autotrading.domain.flows.cycle_record import FailedAttempt
from autotrading.domain.flows.cycle_step import CycleStep
from autotrading.domain.flows.exit_plan import ExitPlan
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.flow_state import FlowState
from autotrading.domain.flows.openings_suspension import MAXIMUM_LOSS_BLOCK, OpeningsSuspension
from autotrading.domain.flows.risk_limits import RiskLimits
from autotrading.domain.flows.risk_outcome import (
    ApprovedClose,
    ApprovedOpening,
    BlockedDecision,
    DeferredOpening,
    RiskOutcome,
    openings_after_closes,
)
from autotrading.domain.flows.trade_intent import OpenIntent
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.flows.waiting_order import FlowWaitingOrder
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.cycles import FakePermanentError, FakeTransientError
from tests.fakes.exchange_limits import FakeExchangeLimitsAdapter
from tests.fakes.opening_blocked_notices import FakeOpeningBlockedNoticeAdapter
from tests.fakes.opening_reduced_notices import FakeOpeningReducedNoticeAdapter
from tests.fakes.pause import FakePauseAdapter
from tests.support.activity import a_position
from tests.support.flows import a_configuration, a_flow
from tests.support.retries import unlimited_retry

PLANNED_AT = datetime(2026, 11, 12, 10, 15, tzinfo=UTC)
ANCHOR = datetime(2026, 11, 12, 10, 0, tzinfo=UTC)
TENANT = TenantId.new()
FLOW = a_flow(
    TENANT, configuration=replace(a_configuration(assets=("BTC", "ETH")), risk_limits=RiskLimits(10, Decimal(100)))
)
EXCHANGE = "Hyperliquid"
PLAN = ExitPlan(Decimal(110000), Decimal(90000))


def position(asset: str, side: TradeSide = TradeSide.SHORT) -> CyclePosition:
    return CyclePosition(asset, side, Decimal("0.0002"), 2, Decimal(100000), Decimal(100000), Decimal(0), None)


def cycle_flow(
    *positions: CyclePosition, realized: str = "0", attributed: tuple[AccountPosition, ...] = ()
) -> CycleFlow:
    state = FlowState(FLOW.id, "USDC", Decimal(100), attributed, Decimal(realized), Decimal(0), Decimal(0))
    return CycleFlow(
        TENANT, FLOW, "test-1", EXCHANGE, ANCHOR, CycleAccount("USDC", Decimal(1000), positions, Decimal(1000)), state
    )


START = cycle_flow(position("BTC"), position("ETH", TradeSide.LONG))


def reversal(asset: str = "BTC", side: TradeSide = TradeSide.LONG, fraction: str = "0.2") -> CycleOrder:
    return CycleOrder(START, ApprovedClose(asset, OpenIntent(asset, side, Decimal(fraction), 2, 70, PLAN)))


class ExecutionsRecorder:
    """Records the executions of the account; it fails first with the errors the test gives it, one per call."""

    def __init__(self) -> None:
        self.commands: list[RecordAccountExecutionsCommand] = []
        self.failing: list[AutotradingError] = []

    def execute(self, command: RecordAccountExecutionsCommand) -> object:
        self.commands.append(command)
        if self.failing:
            raise self.failing.pop(0)
        return ()


class FlowReader:
    """The flow as the exchange shows it after the closes: what the test says."""

    def __init__(self, flow: CycleFlow) -> None:
        self.flow = flow
        self.commands: list[ReadCycleFlowCommand] = []

    def execute(self, command: ReadCycleFlowCommand) -> CycleFlow:
        self.commands.append(command)
        return self.flow


class OrderSender:
    def __init__(self) -> None:
        self.sent: list[tuple[UUID, datetime, tuple[CycleOrder, ...]]] = []

    def execute(self, flow_id: UUID, planned_at: datetime, orders: Sequence[CycleOrder]) -> Sequence[object]:
        self.sent.append((flow_id, planned_at, tuple(orders)))
        return tuple(f"inviato {order.outcome.asset}" for order in orders)


class LossGuard:
    def __init__(self, *, suspended: bool = False) -> None:
        self.suspended = suspended
        self.guarded: list[CycleFlow] = []

    def execute(self, flow: CycleFlow) -> OpeningsSuspension | None:
        self.guarded.append(flow)
        return OpeningsSuspension("perdita giornaliera 6% oltre il 5%", flow.started_at) if self.suspended else None


class Bench:
    def __init__(self, after: CycleFlow, *, suspended: bool = False) -> None:
        self.recorder = ExecutionsRecorder()
        self.reader = FlowReader(after)
        self.sender = OrderSender()
        self.guard = LossGuard(suspended=suspended)
        self.limits = FakeExchangeLimitsAdapter()
        self.reduced = FakeOpeningReducedNoticeAdapter()
        self.blocked = FakeOpeningBlockedNoticeAdapter()
        self.waits = FakePauseAdapter()

    def reverse(self, *decided: CycleOrder | OpenIntent) -> ExecutionsAfterCloses:
        """The second step after the orders of the cycle and the openings deferred to its closes, in their order."""
        use_case = OpenAfterClosesUseCase(
            self.recorder,
            self.reader,
            CheckRiskUseCase({EXCHANGE: self.limits}),
            self.guard,
            self.reduced,
            self.blocked,
            self.sender,
            unlimited_retry(self.waits),
        )
        return use_case.execute(FLOW.id.value, PLANNED_AT, ANCHOR, review_of(decided))


def review_of(decided: tuple[CycleOrder | OpenIntent, ...]) -> RiskReview[CycleOrder]:
    orders = tuple(each for each in decided if isinstance(each, CycleOrder))
    outcomes = tuple(_outcome_of(each) for each in decided)
    return RiskReview(orders, outcomes, openings_after_closes(outcomes))


def _outcome_of(decided: CycleOrder | OpenIntent) -> RiskOutcome:
    if isinstance(decided, CycleOrder):
        return decided.outcome
    return DeferredOpening(decided.asset, decided)


def test_the_opening_of_a_reversal_is_checked_on_the_money_of_the_flow_after_the_close_and_sent() -> None:
    after = cycle_flow(position("ETH", TradeSide.LONG), realized="-5")
    bench = Bench(after)

    reversed_ = bench.reverse(reversal())

    opening = ApprovedOpening("BTC", TradeSide.LONG, Decimal(38), 2, (), PLAN)
    assert reversed_ == ExecutionsAfterCloses(("inviato BTC",), (opening,), {"BTC": Decimal(95)})
    flow = replace(START, account=after.account, attributed=after.attributed, alarm=after.alarm)
    assert bench.sender.sent == [(FLOW.id.value, PLANNED_AT, (CycleOrder(flow, opening),))]


def test_the_account_is_reconciled_before_the_flow_is_read_again() -> None:
    bench = Bench(cycle_flow())

    bench.reverse(reversal())

    assert bench.recorder.commands == [RecordAccountExecutionsCommand(FLOW.assigned_account_id)]
    assert bench.reader.commands == [ReadCycleFlowCommand(FlowId(FLOW.id.value), ANCHOR, reconciled=False)]


def test_the_opening_keeps_the_version_of_the_configuration_read_at_the_start_of_the_cycle() -> None:
    changed = replace(FLOW, configuration=replace(FLOW.configuration, version=2))
    bench = Bench(replace(cycle_flow(), flow=changed))

    bench.reverse(reversal())

    [(_, _, (order,))] = bench.sender.sent
    assert order.flow.flow == FLOW


def test_an_opening_whose_close_was_not_executed_is_blocked_and_never_sent() -> None:
    bench = Bench(cycle_flow(position("BTC")))

    reversed_ = bench.reverse(reversal())

    assert reversed_ == ExecutionsAfterCloses(
        (), (BlockedDecision("BTC", "apertura BTC non eseguita: chiusura non eseguita"),), {}
    )
    assert bench.sender.sent == []


def test_suspended_openings_block_the_opening_of_a_reversal_and_tell_it() -> None:
    bench = Bench(cycle_flow(), suspended=True)

    reversed_ = bench.reverse(reversal())

    assert reversed_.openings == (BlockedDecision.opening("BTC", MAXIMUM_LOSS_BLOCK),)
    assert bench.blocked.told == [("alfa", "BTC", MAXIMUM_LOSS_BLOCK)]
    assert bench.sender.sent == []


def test_the_guard_of_the_losses_reads_the_flow_after_the_close() -> None:
    after = cycle_flow(realized="-5")
    bench = Bench(after)

    bench.reverse(reversal())

    [guarded] = bench.guard.guarded
    assert guarded.attributed == after.attributed


def test_an_opening_of_a_reversal_reduced_by_the_risk_check_is_told() -> None:
    limited = replace(FLOW, configuration=replace(FLOW.configuration, risk_limits=RiskLimits(10, Decimal(10))))
    bench = Bench(cycle_flow())

    bench.reverse(CycleOrder(replace(START, flow=limited), reversal().outcome))

    assert bench.reduced.told == [("alfa", "BTC", Decimal(20), Decimal(10))]


def test_the_outcomes_follow_the_order_of_the_reversals() -> None:
    bench = Bench(cycle_flow(position("BTC")))

    reversed_ = bench.reverse(reversal("ETH", TradeSide.SHORT, "0.1"), reversal())

    outcomes = reversed_.openings
    assert isinstance(outcomes, tuple)
    assert [(type(outcome), outcome.asset) for outcome in outcomes] == [
        (ApprovedOpening, "ETH"),
        (BlockedDecision, "BTC"),
    ]


def test_orders_without_reversals_have_no_second_step() -> None:
    bench = Bench(cycle_flow())

    reversed_ = bench.reverse(CycleOrder(START, ApprovedClose("ETH")))

    assert reversed_ == ExecutionsAfterCloses((), ())
    assert (bench.recorder.commands, bench.reader.commands, bench.sender.sent) == ([], [], [])


# ADR-errori-temporanei-ritentati-in-ogni-passo-del-ciclo: the readings after the closes are retried, never the orders.
def test_a_temporary_error_of_the_readings_after_the_closes_is_retried_and_recorded() -> None:
    bench = Bench(cycle_flow())
    bench.recorder.failing = [FakeTransientError("exchange non raggiungibile")]

    reversed_ = bench.reverse(reversal())

    assert len(bench.recorder.commands) == 2
    assert len(bench.sender.sent) == 1
    assert bench.waits.pauses == [5.0]
    assert reversed_.failed_attempts == (
        FailedAttempt(CycleStep.ORDER_EXECUTION, 1, "FakeTransientError", "exchange non raggiungibile"),
    )


def test_a_permanent_error_of_the_readings_after_the_closes_sends_nothing() -> None:
    bench = Bench(cycle_flow())
    bench.recorder.failing = [FakePermanentError("credenziali del conto non valide")]

    with pytest.raises(FakePermanentError):
        bench.reverse(reversal())

    assert (len(bench.recorder.commands), bench.sender.sent, bench.waits.pauses) == (1, [], [])


def test_a_reversal_without_failures_records_no_failed_attempt() -> None:
    reversed_ = Bench(cycle_flow()).reverse(reversal())

    assert reversed_.failed_attempts == ()


def waiting_closing(asset: str = "BTC") -> FlowWaitingOrder:
    return FlowWaitingOrder(
        asset, TradeSide.SHORT, False, Decimal(100010), Decimal("0.0002"), Decimal(0), 2, PLANNED_AT
    )


def test_an_opening_whose_close_waits_at_limit_is_checked_as_after_the_close_and_sent() -> None:
    """ADR-ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti: the orders context hands it to the close."""
    after = cycle_flow(position("BTC"))
    after = replace(after, attributed=after.attributed.waiting((waiting_closing(),)))
    bench = Bench(after)

    reversed_ = bench.reverse(reversal())

    opening = ApprovedOpening("BTC", TradeSide.LONG, Decimal(40), 2, (), PLAN)
    assert reversed_.openings == (opening,)
    [(_, _, (order,))] = bench.sender.sent
    assert order.outcome == opening


def test_a_close_waiting_on_another_asset_leaves_the_opening_blocked() -> None:
    after = cycle_flow(position("BTC"))
    after = replace(after, attributed=after.attributed.waiting((waiting_closing("ETH"),)))
    bench = Bench(after)

    reversed_ = bench.reverse(reversal())

    assert reversed_.openings == (BlockedDecision("BTC", "apertura BTC non eseguita: chiusura non eseguita"),)
    assert bench.sender.sent == []


def deferred(asset: str = "SOL", fraction: str = "0.1") -> OpenIntent:
    return OpenIntent(asset, TradeSide.LONG, Decimal(fraction), 2, 70, PLAN)


# ADR-aperture-controllate-dopo-le-chiusure-del-ciclo: the openings of a cycle with a close are checked after it.
def test_an_opening_deferred_to_the_closes_is_checked_on_the_liquidity_after_them_and_sent() -> None:
    bench = Bench(cycle_flow(position("BTC")))

    after = bench.reverse(CycleOrder(START, ApprovedClose("ETH")), deferred())

    opening = ApprovedOpening("SOL", TradeSide.LONG, Decimal(20), 2, (), PLAN)
    assert after == ExecutionsAfterCloses(("inviato SOL",), (opening,), {"SOL": Decimal(100)})


def test_an_opening_deferred_to_a_close_refused_meets_the_liquidity_the_flow_still_has() -> None:
    still_open = position("ETH", TradeSide.LONG)
    bench = Bench(cycle_flow(still_open, attributed=(a_position("ETH", margin=Decimal(30)),)))

    after = bench.reverse(CycleOrder(START, ApprovedClose("ETH")), deferred(fraction="0.9"))

    assert after.openings == (BlockedDecision("SOL", "liquidità del flusso insufficiente: 70 USDC"),)
    assert after.liquidity == {"SOL": Decimal(70)}
    assert bench.sender.sent == []


def test_an_opening_deferred_follows_no_close_in_particular() -> None:
    bench = Bench(START)

    after = bench.reverse(CycleOrder(START, ApprovedClose("ETH")), deferred())

    assert isinstance(after.openings, tuple)
    assert [type(outcome) for outcome in after.openings] == [ApprovedOpening]


def test_the_openings_after_the_closes_are_checked_in_the_order_of_the_decisions_on_one_check() -> None:
    bench = Bench(cycle_flow())

    after = bench.reverse(deferred(), reversal())

    assert after.liquidity == {"SOL": Decimal(100), "BTC": Decimal(90)}
    assert [order.outcome.asset for _, _, orders in bench.sender.sent for order in orders] == ["SOL", "BTC"]


def test_an_opening_deferred_on_an_asset_still_open_is_blocked_as_every_opening_there() -> None:
    bench = Bench(START)

    after = bench.reverse(CycleOrder(START, ApprovedClose("BTC")), deferred("ETH"))

    assert after.openings == (BlockedDecision("ETH", "posizione già aperta su ETH"),)


def test_the_opening_of_a_reversal_with_quota_zero_is_blocked_untold_and_never_sent() -> None:
    # Bug 777, ADR apertura-con-quota-zero-senza-ordine: the close goes, no position opens, no notice of a block.
    minimum = replace(FLOW, configuration=replace(FLOW.configuration, bring_to_minimum=True))
    bench = Bench(cycle_flow())

    after = bench.reverse(CycleOrder(replace(START, flow=minimum), reversal(fraction="0").outcome))

    assert after.openings == (BlockedDecision("BTC", "quota 0: nessuna apertura"),)
    assert (bench.blocked.told, bench.sender.sent) == ([], [])
