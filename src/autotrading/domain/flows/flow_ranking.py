from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from autotrading.domain.flows.capital_change import CapitalChange
from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.errors import RankingWithoutEquityError
from autotrading.domain.flows.flow_decider import FlowDecider
from autotrading.domain.flows.flow_return import FlowReturn
from autotrading.domain.flows.flow_statistics import FlowStatistics
from autotrading.domain.flows.model_cutoff import NO_NOTICE, CutoffNotice
from autotrading.domain.flows.trial import TrialPeriod

PERCENT = Decimal(100)


@dataclass(frozen=True, slots=True)
class RankedTrial:
    """The completed trial a row of the ranking shows instead of a flow, with the period it replayed (R4.2.4)."""

    id: UUID
    period: TrialPeriod
    notice: CutoffNotice = NO_NOTICE


class RankedKind(StrEnum):
    """What a row of the ranking is of, as it is told to whoever reads it."""

    FLOW = "flow"
    TRIAL = "trial"


@dataclass(frozen=True, slots=True)
class FlowRanking:
    """A row of the ranking of the flows over a period (R2.4.2, ADR 0135).

    The return goes from the first to the last equity of the curve of the period, the value of the flow now when the
    period reaches now (ADR periodo-chiuso-sul-valore-attuale-del-flusso), compounded across the changes of the capital
    between them (R3.4.3), and is not available when the first is not positive. The maximum drawdown is the largest
    fall, in percent, of the equity from a previous positive peak of the period. The rest are the statistics of the
    same period (R2.2.6).
    """

    flow_id: UUID
    flow_name: str
    return_percent: Decimal | None
    max_drawdown_percent: Decimal
    statistics: FlowStatistics
    # How the flow decides, as the ranking shows it beside its name (R7.1.1); None where nobody asked for it.
    decider: FlowDecider | None = None
    # None for a flow; a trial is ranked with the id and the name of its flow (R4.2.4).
    trial: RankedTrial | None = None

    @property
    def kind(self) -> RankedKind:
        return RankedKind.FLOW if self.trial is None else RankedKind.TRIAL

    @property
    def trial_id(self) -> UUID | None:
        return None if self.trial is None else self.trial.id

    @property
    def trial_since(self) -> datetime | None:
        return None if self.trial is None else self.trial.period.since

    @property
    def trial_until(self) -> datetime | None:
        return None if self.trial is None else self.trial.period.until

    @property
    def cutoff_notice(self) -> CutoffNotice:
        """What the cutoff of the model says of a trial; a flow has no warning (R4.2.5)."""
        return NO_NOTICE if self.trial is None else self.trial.notice

    @classmethod
    def of(
        cls,
        flow_id: UUID,
        flow_name: str,
        snapshots: Sequence[EquitySnapshot],
        statistics: FlowStatistics,
        changes: Iterable[CapitalChange] = (),
    ) -> FlowRanking:
        if not snapshots:
            raise RankingWithoutEquityError
        curve = [snapshot.equity for snapshot in snapshots]
        flow_return = FlowReturn.over(snapshots, changes).percent
        return cls(flow_id, flow_name, flow_return, _max_drawdown_of(curve), statistics)


def ranked_by_return(rankings: Iterable[FlowRanking]) -> tuple[FlowRanking, ...]:
    """The rows from the highest return; a flow without return closes the ranking, the name breaks a tie."""
    return tuple(sorted(rankings, key=_by_return))


def _by_return(ranking: FlowRanking) -> tuple[bool, Decimal, str]:
    unavailable = ranking.return_percent is None
    return unavailable, -(ranking.return_percent or Decimal(0)), ranking.flow_name


def _max_drawdown_of(curve: Iterable[Decimal]) -> Decimal:
    peak = Decimal(0)
    deepest = Decimal(0)
    for equity in curve:
        peak = max(peak, equity)
        if peak > 0:
            deepest = max(deepest, (peak - equity) / peak * PERCENT)
    return deepest
