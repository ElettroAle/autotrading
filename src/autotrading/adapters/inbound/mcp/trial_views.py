"""What the tools of the trials answer: the same values the API gives (R4.2.1)."""

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from autotrading.adapters.inbound.mcp.formats import optional_percent
from autotrading.application.flows.estimate_trial import TrialEstimate
from autotrading.application.flows.list_trials import ListedTrial
from autotrading.application.flows.read_trial import TrialView
from autotrading.application.flows.set_model_cutoff import DeclaredModelCutoff
from autotrading.domain.flows.closed_position import ClosedPosition
from autotrading.domain.flows.trial import Trial
from autotrading.domain.flows.trial_results import TrialCycle, TrialEquity, TrialStatistics


@dataclass(frozen=True, slots=True)
class TrialEstimateView:
    cycles: int
    model: str | None
    model_calls: int
    # Null when nobody knows the price of a call.
    model_cost_usd: Decimal | None
    cost_basis: str | None
    model_cutoff: date | None
    cutoff_origin: str | None
    potentially_tainted: bool
    cutoff_warning: str | None
    capital: Decimal
    slippage_percent: Decimal

    @classmethod
    def of(cls, estimate: TrialEstimate) -> TrialEstimateView:
        trial, cost = estimate.trial, estimate.cost
        return cls(
            trial.cycles_total,
            trial.model,
            cost.model_calls,
            cost.total_usd,
            cost.basis,
            estimate.cutoff_day,
            estimate.cutoff_origin,
            estimate.notice.potentially_tainted,
            estimate.notice.message,
            trial.terms.capital,
            trial.terms.slippage_percent,
        )


@dataclass(frozen=True, slots=True)
class ModelCutoffView:
    model: str
    cutoff: date | None

    @classmethod
    def of(cls, declared: DeclaredModelCutoff) -> ModelCutoffView:
        return cls(declared.model, declared.cutoff)


@dataclass(frozen=True, slots=True)
class TrialSummaryView:
    id: UUID
    flow_id: UUID
    flow_name: str
    version: int
    status: str
    since: datetime
    until: datetime
    capital: Decimal
    slippage_percent: Decimal
    classic_strategy: str | None
    parameters: Mapping[str, str | None]
    preset: str | None
    assets: tuple[str, ...] | None
    model: str | None
    changed_model: str | None
    instructions: str | None
    cycle_minutes: int
    cycles_done: int
    cycles_total: int
    requested_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    failure: str | None
    notes: tuple[str, ...]

    @classmethod
    def of(cls, trial: Trial) -> TrialSummaryView:
        return cls(
            trial.id.value,
            trial.subject.flow_id.value,
            trial.subject.flow_name,
            trial.subject.version,
            trial.status.value,
            trial.period.since,
            trial.period.until,
            trial.terms.capital,
            trial.terms.slippage_percent,
            trial.changes.classic_strategy,
            dict(trial.changes.parameters),
            trial.changes.preset,
            trial.changes.assets,
            trial.model,
            trial.changes.model,
            trial.changes.instructions,
            trial.cycle_minutes,
            trial.cycles_done,
            trial.cycles_total,
            trial.requested_at,
            trial.started_at,
            trial.finished_at,
            trial.failure,
            trial.notes,
        )


@dataclass(frozen=True, slots=True)
class ListedTrialView(TrialSummaryView):
    # The figures of a completed trial, null before (R4.2.4).
    return_percent: Decimal | None
    max_drawdown_percent: Decimal | None
    potentially_tainted: bool
    cutoff_warning: str | None

    @classmethod
    def listing(cls, listed: ListedTrial) -> ListedTrialView:
        statistics = listed.statistics
        return cls(
            **asdict(TrialSummaryView.of(listed.trial)),
            return_percent=None if statistics is None else statistics.return_percent,
            max_drawdown_percent=None if statistics is None else statistics.max_drawdown_percent,
            potentially_tainted=listed.notice.potentially_tainted,
            cutoff_warning=listed.notice.message,
        )


@dataclass(frozen=True, slots=True)
class TrialListView:
    trials: tuple[ListedTrialView, ...]


@dataclass(frozen=True, slots=True)
class TrialEquityView:
    at: datetime
    equity: Decimal
    # From the first point of the period, in percent with two decimals, as on the curve of a flow (ADR 0137).
    change_percent: str | None
    btc_value: Decimal | None

    @classmethod
    def of(cls, view: TrialView, point: TrialEquity) -> TrialEquityView:
        change = view.curve.change_percent(point.snapshot)
        return cls(point.snapshot.planned_at, point.snapshot.equity, optional_percent(change), point.btc_value)


@dataclass(frozen=True, slots=True)
class TrialPositionView:
    asset: str
    side: str
    leverage: int
    margin: Decimal
    opened_at: datetime
    open_price: Decimal
    closed_at: datetime
    close_price: Decimal
    fees: Decimal
    net_pnl: Decimal
    reason: str

    @classmethod
    def of(cls, position: ClosedPosition) -> TrialPositionView:
        return cls(
            position.asset,
            position.side.value,
            position.leverage,
            position.margin,
            position.opening.at,
            position.opening.price,
            position.closing.at,
            position.closing.price,
            position.fees,
            position.net_pnl,
            position.reason.value,
        )


@dataclass(frozen=True, slots=True)
class TrialStatisticsView:
    return_percent: Decimal | None
    max_drawdown_percent: Decimal
    operations: int
    win_rate_percent: Decimal | None
    total_fees: Decimal
    funding: Decimal
    btc_return_percent: Decimal | None
    model_cost_usd: Decimal
    model_calls_without_cost: int

    @classmethod
    def of(cls, statistics: TrialStatistics | None) -> TrialStatisticsView | None:
        if statistics is None:
            return None
        return cls(
            statistics.return_percent,
            statistics.max_drawdown_percent,
            statistics.operations.operations,
            statistics.operations.win_rate_percent,
            statistics.total_fees,
            statistics.funding,
            statistics.btc_return_percent,
            statistics.operations.model_cost_usd,
            statistics.operations.model_calls_without_cost,
        )


@dataclass(frozen=True, slots=True)
class TrialDetailView:
    trial: TrialSummaryView
    statistics: TrialStatisticsView | None
    equity: tuple[TrialEquityView, ...]
    positions: tuple[TrialPositionView, ...]
    potentially_tainted: bool
    cutoff_warning: str | None

    @classmethod
    def of(cls, view: TrialView) -> TrialDetailView:
        return cls(
            TrialSummaryView.of(view.trial),
            TrialStatisticsView.of(view.statistics),
            tuple(TrialEquityView.of(view, point) for point in view.results.equity),
            tuple(TrialPositionView.of(position) for position in view.results.positions),
            view.notice.potentially_tainted,
            view.notice.message,
        )


@dataclass(frozen=True, slots=True)
class TrialDecisionView:
    asset: str
    action: str
    direction: str | None
    reasoning: str


@dataclass(frozen=True, slots=True)
class TrialCycleView:
    planned_at: datetime
    outcome: str
    decisions: tuple[TrialDecisionView, ...]
    documents: Mapping[str, object]
    failure: str | None
    model_cost_usd: Decimal | None

    @classmethod
    def of(cls, cycle: TrialCycle) -> TrialCycleView:
        decisions = tuple(
            TrialDecisionView(
                each.asset,
                each.action.value,
                None if each.direction is None else each.direction.value,
                each.reasoning,
            )
            for each in cycle.decisions
        )
        return cls(
            cycle.planned_at,
            cycle.outcome.value,
            decisions,
            dict(cycle.documents),
            cycle.failure,
            cycle.model_cost_usd,
        )


@dataclass(frozen=True, slots=True)
class TrialCyclesView:
    cycles: tuple[TrialCycleView, ...]


@dataclass(frozen=True, slots=True)
class TrialDeletedView:
    deleted: UUID
