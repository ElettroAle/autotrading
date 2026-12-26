"""The curve a period of a flow is measured on (ADR periodo-chiuso-sul-valore-attuale-del-flusso)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.flow_state import FlowState
from autotrading.domain.flows.period_curve import period_curve
from autotrading.domain.flows.statistics_period import TimeWindow

NOW = datetime(2026, 12, 22, 21, 51, tzinfo=UTC)
FLOW_ID = FlowId.new()
ZERO = Decimal(0)


def recorded(days_ago: int, equity: str) -> EquitySnapshot:
    return EquitySnapshot(FLOW_ID.value, NOW - timedelta(days=days_ago), Decimal(equity), ZERO, ZERO, ZERO, ZERO)


def worth(value: str) -> FlowState:
    return FlowState(FLOW_ID, "USDC", Decimal(value), (), ZERO, ZERO, ZERO)


class StateReader:
    """The state of the flow read now, counting how many times it is asked."""

    def __init__(self, value: str) -> None:
        self.value = value
        self.reads = 0

    def __call__(self) -> FlowState:
        self.reads += 1
        return worth(self.value)


def test_a_window_reaching_now_closes_on_the_value_of_the_flow_read_now() -> None:
    cycles = (recorded(3, "1000"), recorded(1, "1100"))

    curve = period_curve(TimeWindow(NOW - timedelta(days=7)), cycles, NOW, StateReader("960"))

    assert curve == (*cycles, EquitySnapshot.of_state(NOW, worth("960")))


def test_the_value_read_now_is_the_last_point_at_the_instant_of_now() -> None:
    curve = period_curve(TimeWindow(), (recorded(1, "1000"),), NOW, StateReader("970"))

    assert (curve[-1].planned_at, curve[-1].equity) == (NOW, Decimal(970))


def test_a_window_ending_before_now_stays_on_the_recorded_equity_without_reading_the_flow() -> None:
    cycles = (recorded(3, "1000"), recorded(2, "1100"))
    reader = StateReader("960")

    curve = period_curve(TimeWindow(NOW - timedelta(days=4), NOW - timedelta(days=1)), cycles, NOW, reader)

    assert curve == cycles
    assert reader.reads == 0


def test_without_recorded_equity_the_period_has_no_curve_and_the_flow_is_not_read() -> None:
    reader = StateReader("960")

    curve = period_curve(TimeWindow(NOW - timedelta(hours=24)), (), NOW, reader)

    assert curve == ()
    assert reader.reads == 0


def test_the_first_point_stays_the_first_equity_recorded_in_the_window() -> None:
    curve = period_curve(TimeWindow(NOW - timedelta(days=7)), (recorded(6, "1000"),), NOW, StateReader("1050"))

    assert curve[0].equity == Decimal(1000)
