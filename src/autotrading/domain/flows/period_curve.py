from collections.abc import Callable, Sequence
from datetime import datetime

from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.flow_state import FlowState
from autotrading.domain.flows.statistics_period import TimeWindow


def period_curve(
    window: TimeWindow,
    recorded: Sequence[EquitySnapshot],
    now: datetime,
    state_now: Callable[[], FlowState],
) -> tuple[EquitySnapshot, ...]:
    """The values a period of a flow is measured on: the equity its cycles recorded in the window, closed on the
    equity of the flow read now when the window reaches now (ADR periodo-chiuso-sul-valore-attuale-del-flusso).

    The value read now is never recorded, and it alone makes no period: without equity recorded in the window the
    curve is empty and the flow is not read. A window that ends before now stays on what its cycles recorded. The gain
    in the period, the return of the statistics and the return and drawdown of the ranking are all measured on it.
    """
    if not recorded or not window.reaches(now):
        return tuple(recorded)
    return (*recorded, EquitySnapshot.of_state(now, state_now()))
