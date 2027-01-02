"""What a trial leaves: its cycles, its equity, the positions it closed and the figures on them (R4.2.1)."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from autotrading.domain.flows.closed_position import ClosedPosition
from autotrading.domain.flows.cycle_record import CycleOutcome
from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.flow_cost import FlowCost
from autotrading.domain.flows.flow_ranking import FlowRanking
from autotrading.domain.flows.flow_return import FlowReturn
from autotrading.domain.flows.flow_statistics import FlowStatistics
from autotrading.domain.flows.recorded_decision import RecordedDecision
from autotrading.domain.flows.statistics_period import TimeWindow

WHOLE_TRIAL = TimeWindow()


@dataclass(frozen=True, slots=True)
class TrialExecution:
    """What the simulated exchange did with an approved order: executed, waiting at limit or refused with its reason."""

    asset: str
    action: str
    status: str
    size: Decimal | None = None
    price: Decimal | None = None
    fee: Decimal | None = None
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class TrialCycle:
    planned_at: datetime
    outcome: CycleOutcome
    decisions: tuple[RecordedDecision, ...] = ()
    # What the risk check and the execution did, as the journal of the cycles describes them.
    documents: Mapping[str, object] = frozendict({})
    failure: str | None = None


@dataclass(frozen=True, slots=True)
class TrialEquity:
    """The equity of the trial at one instant, beside the value of the same capital only holding BTC (R4.2.1)."""

    snapshot: EquitySnapshot
    btc_value: Decimal | None


@dataclass(frozen=True, slots=True)
class TrialStep:
    """What one step of a trial adds: a cycle, if one ran, the equity after it and the positions closed since."""

    cycle: TrialCycle | None
    equity: TrialEquity
    closed: tuple[ClosedPosition, ...]
    cycles_done: int


@dataclass(frozen=True, slots=True)
class TrialResults:
    equity: tuple[TrialEquity, ...]
    positions: tuple[ClosedPosition, ...]

    def within(self, window: TimeWindow) -> TrialResults:
        """The equity of the instants of the window and the positions closed in it."""
        return TrialResults(
            tuple(point for point in self.equity if window.contains(point.snapshot.planned_at)),
            tuple(position for position in self.positions if window.contains(position.closing.at)),
        )

    def ranking(self, flow_id: UUID, flow_name: str, window: TimeWindow = WHOLE_TRIAL) -> FlowRanking | None:
        """The figures of the trial over the window, as those of a flow (R2.4.2); None without equity in it. A trial
        has no model cost.

        The return starts from the virtual money while the window holds the start of the trial, from its first point in
        the window otherwise (R4.2.4).
        """
        shown = self.within(window)
        if not shown.equity:
            return None
        snapshots = [point.snapshot for point in shown.equity]
        statistics = FlowStatistics.of(shown.positions, FlowCost.of(()), snapshots)
        ranking = FlowRanking.of(flow_id, flow_name, snapshots, statistics)
        first = snapshots[0]
        start = first.allocated_capital if shown.equity[0] == self.equity[0] else first.equity
        return replace(ranking, return_percent=FlowReturn(start, snapshots[-1].equity).percent)


@dataclass(frozen=True, slots=True)
class TrialStatistics:
    """The figures of a trial, computed as those of the flows (R2.2.6, R2.4.2)."""

    return_percent: Decimal | None
    max_drawdown_percent: Decimal
    operations: FlowStatistics
    total_fees: Decimal
    funding: Decimal
    btc_return_percent: Decimal | None

    @classmethod
    def of(cls, results: TrialResults) -> TrialStatistics | None:
        """None before the first equity of the trial."""
        ranking = results.ranking(results.equity[0].snapshot.flow_id, "") if results.equity else None
        if ranking is None:
            return None
        opening, last = results.equity[0].snapshot, results.equity[-1]
        btc_value = last.btc_value
        return cls(
            ranking.return_percent,
            ranking.max_drawdown_percent,
            ranking.statistics,
            last.snapshot.fees,
            last.snapshot.funding,
            None if btc_value is None else FlowReturn(opening.allocated_capital, btc_value).percent,
        )
