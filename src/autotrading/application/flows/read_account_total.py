from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from autotrading.application.flows.ports import (
    EquitySnapshotRepositoryPort,
    FlowAccountDirectoryPort,
    FlowRepositoryPort,
)
from autotrading.application.flows.read_flow_state import ReadFlowStateCommand, ReadFlowStateUseCase
from autotrading.domain.flows.account_total import AccountTotal, FlowShare
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.period_curve import period_curve
from autotrading.domain.flows.statistics_period import StatisticsPeriod, StatisticsPeriodKind, TimeWindow


@dataclass(frozen=True, slots=True)
class ReadAccountTotalCommand:
    """The account and the period of its total, the same periods as the statistics (ADR 0122)."""

    account_id: UUID
    period: str = StatisticsPeriodKind.ALL.value
    since: datetime | None = None
    until: datetime | None = None


@dataclass(frozen=True, slots=True)
class AccountTotalReadings:
    """What a flow of the account is read from: its state now and the equity its cycles recorded."""

    flow_state: ReadFlowStateUseCase
    equity: EquitySnapshotRepositoryPort


class ReadAccountTotalUseCase:
    """The flows of an account that hold it, neither drafts nor archived, together in the period the user chooses
    (R2.2.9, ADR vista-complessiva-del-conto-come-lettura-dalle-letture-registrate).

    Each flow is read as its own page reads it: its state now, quotas included, and the curve of the period, closed on
    that state when the period reaches now (ADR periodo-chiuso-sul-valore-attuale-del-flusso). An account the tenant
    lacks is not found before anything is read.
    """

    def __init__(
        self,
        flows: FlowRepositoryPort,
        accounts: FlowAccountDirectoryPort,
        readings: AccountTotalReadings,
        currency: str,
        clock: Callable[[], datetime],
    ) -> None:
        self._flows = flows
        self._accounts = accounts
        self._readings = readings
        self._currency = currency
        self._clock = clock

    def execute(self, command: ReadAccountTotalCommand) -> AccountTotal:
        period = StatisticsPeriod.named(command.period, command.since, command.until)
        self._accounts.exchange_of(command.account_id)
        now = self._clock()
        window = period.window(now)
        shares = [self._share_of(flow, window, now) for flow in self._flows_of(command.account_id)]
        return AccountTotal.of(self._currency, shares, now)

    def _flows_of(self, account_id: UUID) -> list[Flow]:
        return [flow for flow in self._flows.list() if flow.account_id == account_id and flow.status.holds_account]

    def _share_of(self, flow: Flow, window: TimeWindow, now: datetime) -> FlowShare:
        state = self._readings.flow_state.execute(ReadFlowStateCommand(flow.id))
        recorded = self._readings.equity.of_flow(flow.id.value, window.ending_by(now))
        curve = period_curve(window, recorded, now, lambda: state)
        return FlowShare(flow.name.value, state, curve)
