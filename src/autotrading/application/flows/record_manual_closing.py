import logging
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from uuid import UUID

from autotrading.application.flows.ports import (
    ClosedPositionRepositoryPort,
    ExitPlanRepositoryPort,
    FlowLedgerPort,
    FlowOpeningsPort,
    FlowRepositoryPort,
    LedgerRecordingPort,
    PositionClosedNoticePort,
    ReportedFillPort,
)
from autotrading.domain.flows.closed_position import CloseReason
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.stop_outcome import ClosingFill

operations = logging.getLogger("autotrading.flows")
# The executions of a closing are looked for around the instant the exchange gave it.
AROUND = timedelta(hours=1)


@dataclass(frozen=True, slots=True)
class QuotaClosings:
    """Where the parts of a closing of the account divided among the quotas of its flows are read from, once
    recorded (R1.1.10)."""

    recording: LedgerRecordingPort
    ledger: FlowLedgerPort


class RecordManualClosingUseCase:
    """A position a user closed by hand ends its exit plan and enters the history of the flow that trades its asset,
    then is told (R1.7.2, R3.1.1, ADR 0061, ADR 0070).

    A closing the exchange did not confirm in time leaves the position as the exchange shows it: nothing to record.
    On a shared asset it enters the history of every flow whose quota it closed, each with the fee and the PnL of its
    quota, at the one price of the closing (R1.1.10, ADR comandi-liquidazione-e-riconciliazione-sulle-quote). A
    position no flow trades, or one the flow never opened, has no history to enter.
    """

    def __init__(  # noqa: PLR0913, PLR0917 - the history of the flows, its notice and the parts of a shared closing
        self,
        flows: FlowRepositoryPort,
        openings: FlowOpeningsPort,
        closed_positions: ClosedPositionRepositoryPort,
        notice: PositionClosedNoticePort,
        exit_plans: ExitPlanRepositoryPort,
        quotas: QuotaClosings,
    ) -> None:
        self._flows = flows
        self._openings = openings
        self._closed_positions = closed_positions
        self._notice = notice
        self._exit_plans = exit_plans
        self._quotas = quotas

    def execute(self, account_id: UUID, asset: str, fill: ReportedFillPort) -> None:
        closing = ClosingFill.reported(fill.average_price, fill.executed_at, fill.fee, fill.realized_pnl)
        if closing is None:
            return
        owners = [
            flow
            for flow in self._flows.list()
            if flow.account_id == account_id and flow.status.holds_account and asset in flow.configuration.assets
        ]
        if not owners:
            return
        if len(owners) == 1:
            self._record(owners[0], asset, closing)
            return
        for flow, part in self._parts(account_id, owners, fill, closing):
            self._record(flow, asset, part)

    def _parts(
        self, account_id: UUID, owners: list[Flow], fill: ReportedFillPort, closing: ClosingFill
    ) -> list[tuple[Flow, ClosingFill]]:
        """The closing as the quota of each flow took part in it, from its executions in the ledger."""
        self._quotas.recording.record(account_id)
        recorded = self._quotas.ledger.recorded_after(account_id, closing.at - AROUND)
        parts = []
        for flow in owners:
            own = [
                entry
                for entry in recorded.entries
                if entry.flow_id == flow.id and entry.execution.order_id == fill.order_id
            ]
            if not own:
                continue
            fee = sum((entry.execution.fee for entry in own), Decimal(0))
            pnl = sum((entry.flow_pnl for entry in own), Decimal(0))
            parts.append((flow, ClosingFill(closing.price, closing.at, fee, pnl)))
        return parts

    def _record(self, flow: Flow, asset: str, closing: ClosingFill) -> None:
        self._exit_plans.remove(flow.id, asset)
        opening = self._openings.last_opening(flow.id, asset)
        if opening is None:
            operations.warning(
                "posizione chiusa a mano senza apertura del flusso",
                extra={"flow_id": str(flow.id.value), "asset": asset},
            )
            return
        position = opening.closed(flow, asset, closing, CloseReason.MANUAL)
        self._closed_positions.add(position)
        self._notice.execute(
            flow.id.value, flow.name.value, asset, position.pnl, CloseReason.MANUAL.value, position.closing.at
        )
