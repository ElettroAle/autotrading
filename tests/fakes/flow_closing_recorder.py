"""Fake of the history of the flows as the orders context reaches it: every closing an order of a flow made."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from autotrading.domain.orders.execution import Execution
from autotrading.domain.orders.execution_shares import ExecutionShares


@dataclass(frozen=True, slots=True)
class RecordedFlowClosing:
    flow_id: UUID
    cycle: datetime
    asset: str
    fill: Execution
    unprotected: bool
    reversing: bool
    shares: ExecutionShares | None


class FakeFlowClosingRecorderAdapter:
    """Keeps the closings a use case records, instead of writing the history of the flow."""

    def __init__(self) -> None:
        self.closings: list[RecordedFlowClosing] = []

    def execute(
        self,
        flow_id: UUID,
        cycle: datetime,
        asset: str,
        fill: Execution,
        *,
        unprotected: bool,
        reversing: bool,
        shares: ExecutionShares | None = None,
    ) -> None:
        self.closings.append(RecordedFlowClosing(flow_id, cycle, asset, fill, unprotected, reversing, shares))
