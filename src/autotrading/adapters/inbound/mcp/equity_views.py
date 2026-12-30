"""The equity curve of a flow as the reading tool answers it, with the fields and the texts of the API."""

from dataclasses import dataclass

from autotrading.adapters.inbound.mcp.formats import amount_text, instant_text, optional_amount, optional_percent
from autotrading.domain.flows.equity_curve import EquityPoint
from autotrading.domain.flows.equity_snapshot import FlowEquity


@dataclass(frozen=True, slots=True)
class EquityPointView:
    """A point of the curve: its instant, its equity, how much it moved from the first point in percent, null when
    that has no equity, and whether a cycle recorded it.
    """

    planned_at: str
    equity: str
    change_percent: str | None
    cycle: bool

    @classmethod
    def of(cls, equity: FlowEquity, point: EquityPoint) -> EquityPointView:
        change = equity.change_percent(point)
        return cls(
            planned_at=instant_text(point.instant),
            equity=amount_text(point.equity),
            # A change of nothing from a negative equity is a negative zero, which reads as a loss.
            change_percent=optional_percent(None if change is None else change + 0),
            cycle=point.cycle,
        )


@dataclass(frozen=True, slots=True)
class FlowEquityView:
    initial_capital: str | None
    points: list[EquityPointView]

    @classmethod
    def of(cls, equity: FlowEquity) -> FlowEquityView:
        return cls(
            initial_capital=optional_amount(equity.initial_capital),
            points=[EquityPointView.of(equity, point) for point in equity.points],
        )
