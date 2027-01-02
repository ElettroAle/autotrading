"""What a trial leaves: its cycles, its equity, the positions it closed and the figures on them (R4.2.1)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from autotrading.domain.flows.closed_position import ClosedPosition
from autotrading.domain.flows.cycle_record import CycleOutcome
from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.flow_cost import FlowCost
from autotrading.domain.flows.flow_ranking import FlowRanking
from autotrading.domain.flows.flow_statistics import FlowStatistics
from autotrading.domain.flows.recorded_decision import RecordedDecision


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
        if not results.equity:
            return None
        snapshots = [point.snapshot for point in results.equity]
        operations = FlowStatistics.of(results.positions, FlowCost.of(()), snapshots)
        initial = snapshots[0].allocated_capital
        last = snapshots[-1]
        ranking = FlowRanking.of(last.flow_id, "", snapshots, operations)
        return cls(
            _percent_from(initial, last.equity),
            ranking.max_drawdown_percent,
            operations,
            last.fees,
            last.funding,
            _btc_return(initial, results.equity),
        )


def _percent_from(initial: Decimal, value: Decimal) -> Decimal | None:
    if initial <= 0:
        return None
    return ((value - initial) / initial * 100).quantize(Decimal("0.01"))


def _btc_return(initial: Decimal, equity: Sequence[TrialEquity]) -> Decimal | None:
    last = equity[-1].btc_value
    return None if last is None else _percent_from(initial, last)
