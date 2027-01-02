"""What a trial leaves: its cycles, its equity, the positions it closed and the figures on them (R4.2.1)."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from autotrading.domain.flows.call_cost import CallCost
from autotrading.domain.flows.closed_position import ClosedPosition
from autotrading.domain.flows.cycle_record import CycleOutcome
from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.flow_cost import CycleCost, FlowCost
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
    # The model call of the cycle and whether it went out without a usage anybody knows (R1.4.6).
    cost: CallCost | None = None
    call_without_usage: bool = False

    @property
    def model_cost(self) -> CycleCost | None:
        """None for a cycle that called no model."""
        if self.cost is None and not self.call_without_usage:
            return None
        return CycleCost(self.planned_at, self.cost)

    @property
    def model_cost_usd(self) -> Decimal | None:
        """What the call of the cycle really cost; None without a call or without a known cost."""
        return None if self.cost is None else self.cost.cost_usd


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
    # The model calls of the cycles, none for a classic strategy.
    costs: tuple[CycleCost, ...] = ()

    def within(self, window: TimeWindow) -> TrialResults:
        """The equity of the instants of the window, the positions closed in it and the calls of its cycles."""
        return TrialResults(
            tuple(point for point in self.equity if window.contains(point.snapshot.planned_at)),
            tuple(position for position in self.positions if window.contains(position.closing.at)),
            tuple(cost for cost in self.costs if window.contains(cost.planned_at)),
        )

    def ranking(self, flow_id: UUID, flow_name: str, window: TimeWindow = WHOLE_TRIAL) -> FlowRanking | None:
        """The figures of the trial over the window, as those of a flow (R2.4.2); None without equity in it.

        The return starts from the virtual money while the window holds the start of the trial, from its first point in
        the window otherwise (R4.2.4).
        """
        shown = self.within(window)
        if not shown.equity:
            return None
        snapshots = [point.snapshot for point in shown.equity]
        statistics = FlowStatistics.of(shown.positions, FlowCost.of(shown.costs), snapshots)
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
