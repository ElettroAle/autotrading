from collections.abc import Sequence
from dataclasses import dataclass

from autotrading.application.flows.ports import EquityReadingRepositoryPort, FlowLedgerPort, FlowRepositoryPort
from autotrading.application.flows.quota_book import read_quota_book
from autotrading.domain.flows.account_activity import AccountActivity
from autotrading.domain.flows.equity_reading import EquityReading
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_state import FlowState
from autotrading.domain.flows.ledger import FlowTotals


@dataclass(frozen=True, slots=True)
class RecordFlowValuesCommand:
    """The flows of an account and what the exchange showed of it, as already read."""

    flows: tuple[Flow, ...]
    activity: AccountActivity


class RecordFlowValuesUseCase:
    """The value of every flow holding the account, from a reading of the account already made: the state attributed to
    the flow (R1.6.1), at the instant of the reading. Nothing is asked to the exchange (R2.2.8, ADR
    valore-dei-flussi-registrato-dal-controllo-dei-conti).
    """

    def __init__(
        self, flows: FlowRepositoryPort, ledger: FlowLedgerPort, readings: EquityReadingRepositoryPort
    ) -> None:
        self._flows = flows
        self._ledger = ledger
        self._readings = readings

    def execute(self, command: RecordFlowValuesCommand) -> None:
        holding = tuple(flow for flow in command.flows if flow.status.holds_account)
        self._readings.record(self._values_of(holding, command.activity))

    def _values_of(self, flows: Sequence[Flow], activity: AccountActivity) -> tuple[EquityReading, ...]:
        flow_ids = tuple(flow.id for flow in flows)
        totals = self._ledger.totals_of(flow_ids)
        changes = self._flows.capital_changes_of(flow_ids)
        accounts = {flow.assigned_account_id for flow in flows}
        books = {
            account_id: read_quota_book(flows, self._ledger, account_id, activity.positions) for account_id in accounts
        }
        states = (
            FlowState.attributed(
                flow,
                books[flow.assigned_account_id].activity_of(flow, activity),
                totals.get(flow.id) or FlowTotals(flow.id),
                changes.get(flow.id, ()),
            )
            for flow in flows
        )
        return tuple(EquityReading.of_state(activity.read_at, state) for state in states)
