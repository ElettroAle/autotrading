from uuid import UUID

from autotrading.application.flows.ports import ExecutedFillPort
from autotrading.application.flows.record_protection_closing import RecordProtectionClosingUseCase
from autotrading.domain.flows.account_reconciliation import ProtectionClosing
from autotrading.domain.flows.closed_position import CloseReason
from autotrading.domain.flows.flow_id import FlowId


class RecordQuotaStopClosingUseCase:
    """The quota the platform closed because the price reached its stop loss or take profit enters the history of its
    flow like a closing by protection (R1.1.10, R1.7.2, ADR stop-delle-quote-sull-exchange-e-sorvegliati).
    """

    def __init__(self, recording: RecordProtectionClosingUseCase) -> None:
        self._recording = recording

    def execute(self, flow_id: UUID, asset: str, protection: str, fill: ExecutedFillPort) -> None:
        closing = ProtectionClosing(
            FlowId(flow_id),
            asset,
            CloseReason[protection],
            fill.realized_pnl,
            fill.fee,
            fill.executed_at,
            of_quota=True,
        )
        self._recording.execute(closing)
