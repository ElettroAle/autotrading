from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import datetime
from uuid import UUID

from autotrading.application.flows.check_risk import CheckedDecisions, CheckRiskCommand, CheckRiskUseCase
from autotrading.application.flows.ports import (
    AccountExecutionsRecorderPort,
    CycleFlowReaderPort,
    ExecutionsAfterCloses,
    FlowLossGuardPort,
    OpeningBlockedNoticePort,
    OpeningReducedNoticePort,
    OrderPort,
    RiskReview,
)
from autotrading.application.flows.read_cycle_flow import ReadCycleFlowCommand
from autotrading.application.flows.record_account_executions import RecordAccountExecutionsCommand
from autotrading.application.flows.transient_retry import TransientRetry
from autotrading.domain.flows.cycle_flow import CycleFlow
from autotrading.domain.flows.cycle_order import CycleOrder
from autotrading.domain.flows.cycle_record import FailedAttempt
from autotrading.domain.flows.cycle_step import CycleStep
from autotrading.domain.flows.opening_review import blocked_openings, reduced_openings
from autotrading.domain.flows.risk_outcome import ApprovedClose, BlockedDecision, approved_of
from autotrading.domain.flows.trade_intent import OpenIntent


class OpenAfterClosesUseCase:
    """The second step of a cycle whose openings wait for its closes, after its orders are sent: the openings of the
    reversals (R1.4.10, ADR inversione-in-due-passi-nel-ciclo) and those of a cycle with an approved close (ADR
    aperture-controllate-dopo-le-chiusure-del-ciclo).

    The account is reconciled first, so the money and the liquidity of the flow count the result of the closes. An
    opening of a reversal whose close the exchange did not execute is never sent; the other openings are checked as
    every opening, in the order of the decisions on one check, on the state read again, with the guard of the losses
    and the notices of the openings reduced or blocked (R3.2.2, R3.5.1), and sent with the configuration read at the
    start of the cycle. An opening deferred to the closes follows no close in particular: after a close refused it meets
    the liquidity the flow still has. An opening whose close waits at limit on the exchange is checked on the state as
    it is once that close is executed, and sent with the others: the orders context hands it to the close, which it
    follows once the position is closed (R1.5.6, ADR ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti).

    A temporary error of the readings after the closes and of the check is retried in the same cycle, the orders are
    sent again by the orders context alone (ADR errori-temporanei-ritentati-in-ogni-passo-del-ciclo).
    """

    def __init__(  # noqa: PLR0913, PLR0917 - the readings after the close, the check of the openings, their sending, retry
        self,
        record_executions: AccountExecutionsRecorderPort,
        read_flow: CycleFlowReaderPort,
        check_risk: CheckRiskUseCase,
        loss_guard: FlowLossGuardPort,
        reduced_notice: OpeningReducedNoticePort,
        blocked_notice: OpeningBlockedNoticePort,
        send_orders: OrderPort[CycleOrder, object],
        retry: TransientRetry,
    ) -> None:
        self._record_executions = record_executions
        self._read_flow = read_flow
        self._check_risk = check_risk
        self._loss_guard = loss_guard
        self._reduced_notice = reduced_notice
        self._blocked_notice = blocked_notice
        self._send_orders = send_orders
        self._retry = retry

    def execute(
        self, flow_id: UUID, planned_at: datetime, anchor: datetime, review: RiskReview[CycleOrder]
    ) -> ExecutionsAfterCloses[object]:
        openings = review.openings_after_closes
        if not openings:
            return ExecutionsAfterCloses((), ())
        failed: list[FailedAttempt] = []
        flow = self._retried(lambda: self._flow_after_closes(review.orders[0].flow, anchor), failed)
        checked = self._checked_after_closes(flow, openings, _reversed_assets(review.orders), failed)
        approved = tuple(CycleOrder(flow, outcome) for outcome in approved_of(checked.outcomes))
        if not approved:
            return ExecutionsAfterCloses((), checked.outcomes, checked.liquidity, tuple(failed))
        executions = tuple(self._send_orders.execute(flow_id, planned_at, approved))
        return ExecutionsAfterCloses(executions, checked.outcomes, checked.liquidity, tuple(failed))

    def _retried[T](self, call: Callable[[], T], failed: list[FailedAttempt]) -> T:
        """The openings after the closes are the second part of the execution of the orders (ADR
        inversione-in-due-passi-nel-ciclo)."""
        return self._retry.run(
            call, lambda attempt, error: failed.append(FailedAttempt.of(CycleStep.ORDER_EXECUTION, attempt, error))
        )

    def _flow_after_closes(self, started: CycleFlow, anchor: datetime) -> CycleFlow:
        """The account and the state now, with the configuration the cycle read at its start (R1.1.3)."""
        self._record_executions.execute(RecordAccountExecutionsCommand(started.flow.assigned_account_id))
        read = self._read_flow.execute(ReadCycleFlowCommand(started.flow.id, anchor, reconciled=False))
        return replace(
            started,
            account=read.account,
            attributed=read.attributed,
            alarm=read.alarm,
            account_exposure=read.account_exposure,
        )

    def _checked_after_closes(
        self,
        flow: CycleFlow,
        openings: tuple[OpenIntent, ...],
        reversed_assets: frozenset[str],
        failed: list[FailedAttempt],
    ) -> CheckedDecisions:
        closing = flow.attributed.waiting_closings
        not_closed = ({position.asset for position in flow.positions} - closing) & reversed_assets
        to_check = tuple(opening for opening in openings if opening.asset not in not_closed)
        checked = self._retried(lambda: self._checked(flow, to_check, closing), failed)
        outcomes = {
            **{asset: BlockedDecision.closing_not_executed(asset) for asset in not_closed},
            **{outcome.asset: outcome for outcome in checked.outcomes},
        }
        return CheckedDecisions(tuple(outcomes[opening.asset] for opening in openings), checked.liquidity)

    def _checked(self, flow: CycleFlow, openings: tuple[OpenIntent, ...], closing: frozenset[str]) -> CheckedDecisions:
        if not openings:
            return CheckedDecisions((), {})
        loss_suspension = self._loss_guard.execute(flow)
        command = CheckRiskCommand(
            openings,
            flow.configuration.risk_policy,
            flow.risk_state(loss_suspension=loss_suspension, closing=closing),
            flow.exchange,
        )
        checked = self._check_risk.execute(command)
        self._tell_openings(flow, command, checked)
        return checked

    def _tell_openings(self, flow: CycleFlow, command: CheckRiskCommand, checked: CheckedDecisions) -> None:
        flow_id, flow_name = flow.flow.id.value, flow.flow.name.value
        for reduction in reduced_openings(command.intents, checked.outcomes, command.state.funds):
            self._reduced_notice.execute(
                flow_id, flow_name, reduction.asset, reduction.requested_margin, reduction.approved_margin
            )
        for blocked in blocked_openings(command.intents, checked.outcomes):
            self._blocked_notice.execute(flow_id, flow_name, blocked.asset, blocked.cause)


def _reversed_assets(orders: Sequence[CycleOrder]) -> frozenset[str]:
    """The assets whose opening follows the close of a reversal: it is sent only once that close is executed."""
    return frozenset(
        order.outcome.asset
        for order in orders
        if isinstance(order.outcome, ApprovedClose) and order.outcome.reopening is not None
    )
