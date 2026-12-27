"""Fake of the history of the flows as the orders context reaches it: every closing an order of a flow made."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from autotrading.domain.orders.execution import Execution


@dataclass(frozen=True, slots=True)
class RecordedFlowClosing:
    flow_id: UUID
    cycle: datetime
    asset: str
    fill: Execution
    unprotected: bool
    reversing: bool
    shares: tuple[Decimal, Decimal, Decimal] | None
    universe_exit: bool = False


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
        shares: tuple[Decimal, Decimal, Decimal] | None = None,
        universe_exit: bool = False,
    ) -> None:
        self.closings.append(
            RecordedFlowClosing(flow_id, cycle, asset, fill, unprotected, reversing, shares, universe_exit)
        )
