import logging
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from autotrading.application.flows.errors import FlowAccountNotFoundError
from autotrading.application.flows.ports import (
    AccountReconciliationIntervalPort,
    AccountReconciliationLockPort,
    AccountWaitingOrdersPort,
    ClockPort,
    FlowRepositoryPort,
    ReconciliationRepositoryPort,
)
from autotrading.application.flows.reconcile_account_for_cycle import AccountReconciliation
from autotrading.application.flows.record_flow_values import RecordFlowValuesCommand, RecordFlowValuesUseCase
from autotrading.domain.errors import AutotradingError
from autotrading.domain.flows.account_activity import AccountActivity
from autotrading.domain.flows.flow import Flow

operations = logging.getLogger("autotrading.flows")
INTERRUPTED = "riconciliazione periodica del conto interrotta"


@dataclass(frozen=True, slots=True)
class ReconcileOpenAccountsCommand:
    """A check of the worker: the accounts of the tenant whose flows held open positions at their last reading."""


@dataclass(frozen=True, slots=True)
class OpenAccountReadings:
    """What tells whether an account is due, without asking the exchange: its last reading, its interval and the
    clock."""

    readings: ReconciliationRepositoryPort
    intervals: AccountReconciliationIntervalPort
    clock: ClockPort


class ReconcileOpenAccountsUseCase:
    """Reconciles, between the cycles, every account of the flows out of draft whose flows held open positions at the
    last reading, once the interval of the account has passed since (Bug 778, ADR
    riconciliazione-periodica-dei-conti-con-posizioni-aperte): a stop loss, a take profit, a liquidation or a closing
    outside the platform enters the history without waiting for the next cycle.

    The account of a flow stopped and archived at once is read once more, since its last reading still had the
    positions its stop closed: their executions enter its totals, the new reading has no position and the account is
    left alone from then on (Bug 812, ADR conto-riletto-e-stato-dopo-lo-stop-e-l-archiviazione-del-flusso).

    The orders at limit waiting on the account are followed first, and an account that had some is due at every check,
    whatever its interval: what they executed enters the ledger at once (R1.5.6, ADR
    ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti).

    The account is held without waiting, apart from the flows: an account with another reconciliation running is left
    to it, and a cycle planned meanwhile starts. An exchange that does not answer leaves the account for the next check,
    and an error on one account leaves the others going: no flow is paused from here.

    The value of every flow of the account is recorded from the same reading, with no request more to the exchange; a
    value that cannot be written leaves the reconciliation done (R2.2.8, ADR
    valore-dei-flussi-registrato-dal-controllo-dei-conti).
    """

    def __init__(  # noqa: PLR0913, PLR0917 - the steps of the check and what each needs
        self,
        flows: FlowRepositoryPort,
        due: OpenAccountReadings,
        lock: AccountReconciliationLockPort,
        reconciliation: AccountReconciliation,
        waiting: AccountWaitingOrdersPort,
        values: RecordFlowValuesUseCase,
    ) -> None:
        self._flows = flows
        self._due = due
        self._lock = lock
        self._reconciliation = reconciliation
        self._waiting = waiting
        self._values = values

    def execute(self, command: ReconcileOpenAccountsCommand) -> None:  # noqa: ARG002 - a check carries no data
        for account_id, flows in self._flows_by_account().items():
            self._reconcile_apart(account_id, flows)

    def _flows_by_account(self) -> dict[UUID, list[Flow]]:
        by_account: dict[UUID, list[Flow]] = {}
        for flow in self._flows.list():
            account_id = flow.account_id
            if account_id is not None and flow.belongs_to(account_id):
                by_account.setdefault(account_id, []).append(flow)
        return by_account

    def _reconcile_apart(self, account_id: UUID, flows: Sequence[Flow]) -> None:
        try:
            followed = self._waiting.execute(account_id)
            if followed or self._is_due(account_id):
                self._reconcile_unless_running(account_id, flows)
        except FlowAccountNotFoundError as error:
            # A removed account keeps its archived flows: nothing of it is left to read, at every check.
            if any(flow.status.holds_account for flow in flows):
                _warn(INTERRUPTED, account_id, error)
        except AutotradingError as error:
            _warn(INTERRUPTED, account_id, error)

    def _is_due(self, account_id: UUID) -> bool:
        reading = self._due.readings.last_reading(account_id)
        if reading is None:
            return False
        interval = self._due.intervals.reconciliation_interval(account_id)
        return reading.due_for_reconciliation(self._due.clock.now(), interval)

    def _reconcile_unless_running(self, account_id: UUID, flows: Sequence[Flow]) -> None:
        with self._lock.try_hold(account_id) as held:
            if not held:
                return
            activity = self._reconciliation.reconcile(flows[0].id)
            self._record_values(account_id, flows, activity)

    def _record_values(self, account_id: UUID, flows: Sequence[Flow], activity: AccountActivity) -> None:
        try:
            self._values.execute(RecordFlowValuesCommand(tuple(flows), activity))
        except AutotradingError as error:
            _warn("valore dei flussi non registrato", account_id, error)


def _warn(message: str, account_id: UUID, error: AutotradingError) -> None:
    operations.warning(message, extra={"account_id": str(account_id), "error": str(error)})
