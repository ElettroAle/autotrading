from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from autotrading.domain.flows.equity_curve import EquityPoint, curve_of
from autotrading.domain.flows.equity_reading import EquityReading
from autotrading.domain.flows.flow_state import FlowState

HUNDRED = Decimal(100)
PERCENT_PLACES = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class EquitySnapshot:
    """The equity of a flow at one cycle, with the parts it is made of (R2.2.3, ADR 0120).

    It is the value of the state attributed to the flow (R1.6.1): the capital allocated plus the realized and the
    unrealized PnL, less the fees and the profits cashed out (R3.4.1); the funding counts as it does in the value of
    the flow.
    """

    flow_id: UUID
    planned_at: datetime
    allocated_capital: Decimal
    realized_pnl: Decimal
    unrealized_pnl: Decimal
    fees: Decimal
    funding: Decimal
    cashed_profit: Decimal = Decimal(0)

    @classmethod
    def of_state(cls, planned_at: datetime, state: FlowState) -> EquitySnapshot:
        return cls(
            flow_id=state.flow_id.value,
            planned_at=planned_at,
            allocated_capital=state.allocated_capital,
            realized_pnl=state.realized_pnl,
            unrealized_pnl=state.unrealized_pnl,
            fees=state.fees,
            funding=state.funding,
            cashed_profit=state.cashed_profit,
        )

    @property
    def equity(self) -> Decimal:
        return (
            self.allocated_capital
            + self.realized_pnl
            + self.unrealized_pnl
            - self.fees
            + self.funding
            - self.cashed_profit
        )


@dataclass(frozen=True, slots=True)
class FlowEquity:
    """The equity curve of a flow: a point for each cycle of the period, the values read between them when asked in
    detail (R2.2.8), and the capital the curve is judged against.

    The initial capital is the capital allocated now, against which the curve is green or red (R1.6.1, ADR 0121); a
    draft has none, and no cycle either (ADR 0124).
    """

    initial_capital: Decimal | None
    snapshots: tuple[EquitySnapshot, ...]
    readings: tuple[EquityReading, ...] = ()
    # Computed once: the change of every point reads them (ADR
    # punti-dell-equity-curve-calcolati-una-volta-per-lettura).
    points: tuple[EquityPoint, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        cycles = tuple(EquityPoint(each.planned_at, each.equity, cycle=True) for each in self.snapshots)
        between = tuple(EquityPoint(each.read_at, each.equity, cycle=False) for each in self.readings)
        object.__setattr__(self, "points", curve_of(cycles, between))

    def change_percent(self, point: EquitySnapshot | EquityPoint) -> Decimal | None:
        """How much the equity of the point moved from the first point of the curve, in percent with two decimals
        (R2.4.3, ADR 0137).

        Curves of flows with different capitals compare on this; it is not defined when the first point has no
        equity to move from.
        """
        first = self.points[0].equity
        if first == 0:
            return None
        change = ((point.equity - first) / first * HUNDRED).quantize(PERCENT_PLACES)
        # No change, even from a negative equity, is no loss: it never shows as -0.00.
        return change.copy_abs() if change == 0 else change
