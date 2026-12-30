from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from autotrading.domain.flows.flow_state import FlowState


@dataclass(frozen=True, slots=True)
class EquityReading:
    """The value of a flow read between its cycles, by the check of the accounts (R2.2.8, ADR
    valore-dei-flussi-registrato-dal-controllo-dei-conti).

    It draws the curve alone: statistics, ranking and loss limits stay on the equity of the cycles.
    """

    flow_id: UUID
    read_at: datetime
    equity: Decimal

    @classmethod
    def of_state(cls, read_at: datetime, state: FlowState) -> EquityReading:
        return cls(state.flow_id.value, read_at, state.total_value)
