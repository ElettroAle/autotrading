"""The trials of the flows on the past (R4.2.1): the estimate, the start with its confirmation, the progress and the
results. The same use cases the tools of the MCP server call.
"""

from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from autotrading.adapters.inbound.api.amounts import amount_text
from autotrading.adapters.inbound.api.equity import percent_change_text
from autotrading.adapters.inbound.api.interval_query import IntervalEnd, IntervalStart, PeriodName
from autotrading.adapters.inbound.api.tenant_use_cases import TenantUseCases
from autotrading.application.flows.estimate_trial import TrialEstimate
from autotrading.application.flows.list_trial_cycles import ListTrialCyclesCommand
from autotrading.application.flows.list_trials import ListedTrial
from autotrading.application.flows.plan_trial import PlanTrialCommand
from autotrading.application.flows.read_trial import ReadTrialCommand, TrialView
from autotrading.application.flows.request_trial import RequestTrialCommand
from autotrading.application.flows.set_model_cutoff import SetModelCutoffCommand
from autotrading.domain.flows.closed_position import ClosedPosition
from autotrading.domain.flows.recorded_decision import RecordedDecision
from autotrading.domain.flows.trial import Trial, TrialChanges
from autotrading.domain.flows.trial_results import TrialCycle, TrialEquity, TrialStatistics


def _optional_amount(amount: Decimal | None) -> str | None:
    return None if amount is None else amount_text(amount)


class TrialRequestBody(BaseModel):
    """The period of a trial and what it changes only for itself: nothing of the flow is written."""

    model_config = ConfigDict(extra="forbid")

    since: AwareDatetime
    until: AwareDatetime
    capital: Decimal | None = None
    slippage_percent: Decimal | None = None
    classic_strategy: str | None = None
    parameters: dict[str, str | None] = Field(default_factory=dict)
    preset: str | None = None
    assets: tuple[str, ...] | None = None
    # Only for a flow that decides with a model: another one, and other instructions.
    model: str | None = None
    instructions: str | None = None

    def command(self, flow_id: UUID) -> PlanTrialCommand:
        changes = TrialChanges(
            self.classic_strategy,
            frozendict(self.parameters),
            self.preset,
            self.assets,
            self.model,
            self.instructions,
        )
        return PlanTrialCommand(flow_id, self.since, self.until, changes, self.capital, self.slippage_percent)


class TrialStartBody(TrialRequestBody):
    # A trial starts only when the user confirms it, after its estimate.
    confirmed: bool = False


class TrialEstimateResponse(BaseModel):
    cycles: int
    model: str | None
    model_calls: int
    # Numbers travel as strings, so no precision is lost on the way (ADR 0018); null when nobody knows the price.
    model_cost_usd: str | None
    cost_basis: str | None
    # The training cutoff of the model, who says so ("catalogo" or "utente") and what the user is warned of (R4.2.5).
    model_cutoff: date | None
    cutoff_origin: str | None
    potentially_tainted: bool
    cutoff_warning: str | None
    capital: str
    slippage_percent: str

    @classmethod
    def of(cls, estimate: TrialEstimate) -> TrialEstimateResponse:
        trial, cost = estimate.trial, estimate.cost
        return cls(
            cycles=trial.cycles_total,
            model=trial.model,
            model_calls=cost.model_calls,
            model_cost_usd=_optional_amount(cost.total_usd),
            cost_basis=cost.basis,
            model_cutoff=estimate.cutoff_day,
            cutoff_origin=estimate.cutoff_origin,
            potentially_tainted=estimate.notice.potentially_tainted,
            cutoff_warning=estimate.notice.message,
            capital=amount_text(trial.terms.capital),
            slippage_percent=amount_text(trial.terms.slippage_percent),
        )


class ModelCutoffBody(BaseModel):
    """The cutoff the user declares for a model; null withdraws the one declared."""

    model_config = ConfigDict(extra="forbid")

    model: str
    cutoff: date | None


class TrialResponse(BaseModel):
    id: UUID
    flow_id: UUID
    flow_name: str
    version: int
    status: str
    since: datetime
    until: datetime
    capital: str
    slippage_percent: str
    classic_strategy: str | None
    parameters: dict[str, str | None]
    preset: str | None
    assets: list[str] | None
    # The model the trial asks; the model and the instructions changed only for it.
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
    notes: list[str]

    @classmethod
    def of(cls, trial: Trial) -> TrialResponse:
        changes = trial.changes
        return cls(
            id=trial.id.value,
            flow_id=trial.subject.flow_id.value,
            flow_name=trial.subject.flow_name,
            version=trial.subject.version,
            status=trial.status.value,
            since=trial.period.since,
            until=trial.period.until,
            capital=amount_text(trial.terms.capital),
            slippage_percent=amount_text(trial.terms.slippage_percent),
            classic_strategy=changes.classic_strategy,
            parameters=dict(changes.parameters),
            preset=changes.preset,
            assets=None if changes.assets is None else list(changes.assets),
            model=trial.model,
            changed_model=changes.model,
            instructions=changes.instructions,
            cycle_minutes=trial.cycle_minutes,
            cycles_done=trial.cycles_done,
            cycles_total=trial.cycles_total,
            requested_at=trial.requested_at,
            started_at=trial.started_at,
            finished_at=trial.finished_at,
            failure=trial.failure,
            notes=list(trial.notes),
        )


class ListedTrialResponse(TrialResponse):
    # The figures the list shows of a completed trial, null before (R4.2.4).
    return_percent: str | None
    max_drawdown_percent: str | None
    # The warning on the cutoff of the model (R4.2.5).
    potentially_tainted: bool
    cutoff_warning: str | None

    @classmethod
    def listing(cls, listed: ListedTrial) -> ListedTrialResponse:
        statistics = listed.statistics
        return cls(
            **TrialResponse.of(listed.trial).model_dump(),
            return_percent=None if statistics is None else _optional_amount(statistics.return_percent),
            max_drawdown_percent=None if statistics is None else amount_text(statistics.max_drawdown_percent),
            potentially_tainted=listed.notice.potentially_tainted,
            cutoff_warning=listed.notice.message,
        )


class TrialEquityResponse(BaseModel):
    at: datetime
    equity: str
    # How much the equity moved from the first point of the period, as on the curve of a flow (ADR 0137).
    change_percent: str | None
    btc_value: str | None

    @classmethod
    def of(cls, view: TrialView, point: TrialEquity) -> TrialEquityResponse:
        return cls(
            at=point.snapshot.planned_at,
            equity=amount_text(point.snapshot.equity),
            change_percent=percent_change_text(view.curve.change_percent(point.snapshot)),
            btc_value=_optional_amount(point.btc_value),
        )


class TrialPositionResponse(BaseModel):
    asset: str
    side: str
    leverage: int
    margin: str
    opened_at: datetime
    open_price: str
    closed_at: datetime
    close_price: str
    fees: str
    pnl: str
    net_pnl: str
    reason: str

    @classmethod
    def of(cls, position: ClosedPosition) -> TrialPositionResponse:
        return cls(
            asset=position.asset,
            side=position.side.value,
            leverage=position.leverage,
            margin=amount_text(position.margin),
            opened_at=position.opening.at,
            open_price=amount_text(position.opening.price),
            closed_at=position.closing.at,
            close_price=amount_text(position.closing.price),
            fees=amount_text(position.fees),
            pnl=amount_text(position.pnl),
            net_pnl=amount_text(position.net_pnl),
            reason=position.reason.value,
        )


class TrialStatisticsResponse(BaseModel):
    return_percent: str | None
    max_drawdown_percent: str
    operations: int
    won: int
    lost: int
    win_rate_percent: str | None
    net_pnl: str
    total_fees: str
    funding: str
    btc_return_percent: str | None
    # What the calls to the model really cost, and how many went out without a known cost.
    model_cost_usd: str
    model_calls_without_cost: int

    @classmethod
    def of(cls, statistics: TrialStatistics | None) -> TrialStatisticsResponse | None:
        if statistics is None:
            return None
        operations = statistics.operations
        return cls(
            return_percent=_optional_amount(statistics.return_percent),
            max_drawdown_percent=amount_text(statistics.max_drawdown_percent),
            operations=operations.operations,
            won=operations.won,
            lost=operations.lost,
            win_rate_percent=_optional_amount(operations.win_rate_percent),
            net_pnl=amount_text(operations.net_pnl),
            total_fees=amount_text(statistics.total_fees),
            funding=amount_text(statistics.funding),
            btc_return_percent=_optional_amount(statistics.btc_return_percent),
            model_cost_usd=amount_text(operations.model_cost_usd),
            model_calls_without_cost=operations.model_calls_without_cost,
        )


class TrialDetailResponse(BaseModel):
    trial: TrialResponse
    statistics: TrialStatisticsResponse | None
    equity: list[TrialEquityResponse]
    positions: list[TrialPositionResponse]
    potentially_tainted: bool
    cutoff_warning: str | None

    @classmethod
    def of(cls, view: TrialView) -> TrialDetailResponse:
        return cls(
            trial=TrialResponse.of(view.trial),
            statistics=TrialStatisticsResponse.of(view.statistics),
            equity=[TrialEquityResponse.of(view, point) for point in view.results.equity],
            positions=[TrialPositionResponse.of(position) for position in view.results.positions],
            potentially_tainted=view.notice.potentially_tainted,
            cutoff_warning=view.notice.message,
        )


class TrialDecisionResponse(BaseModel):
    asset: str
    action: str
    direction: str | None
    confidence: int | None
    reasoning: str

    @classmethod
    def of(cls, decision: RecordedDecision) -> TrialDecisionResponse:
        return cls(
            asset=decision.asset,
            action=decision.action.value,
            direction=None if decision.direction is None else decision.direction.value,
            confidence=decision.confidence,
            reasoning=decision.reasoning,
        )


class TrialCycleResponse(BaseModel):
    planned_at: datetime
    outcome: str
    decisions: list[TrialDecisionResponse]
    # What the risk check and the execution did with the decisions.
    documents: dict[str, object]
    failure: str | None
    # What the call to the model of the cycle really cost; null without a call or without a known cost.
    model_cost_usd: str | None

    @classmethod
    def of(cls, cycle: TrialCycle) -> TrialCycleResponse:
        return cls(
            planned_at=cycle.planned_at,
            outcome=cycle.outcome.value,
            decisions=[TrialDecisionResponse.of(decision) for decision in cycle.decisions],
            documents=dict(cycle.documents),
            failure=cycle.failure,
            model_cost_usd=_optional_amount(cycle.model_cost_usd),
        )


def trials_router(use_cases_of_request: Callable[..., TenantUseCases]) -> APIRouter:
    router = APIRouter(tags=["prove sullo storico"])
    requested = Annotated[TenantUseCases, Depends(use_cases_of_request)]

    @router.post("/flows/{flow_id}/trials/estimate")
    def estimate_trial(flow_id: UUID, body: TrialRequestBody, use_cases: requested) -> TrialEstimateResponse:
        estimate = use_cases.estimate_trial.execute(body.command(flow_id))
        return TrialEstimateResponse.of(estimate)

    @router.post("/flows/{flow_id}/trials", status_code=status.HTTP_201_CREATED)
    def start_trial(flow_id: UUID, body: TrialStartBody, use_cases: requested) -> TrialResponse:
        command = RequestTrialCommand(body.command(flow_id), body.confirmed)
        return TrialResponse.of(use_cases.request_trial.execute(command))

    @router.get("/trials")
    def list_trials(use_cases: requested) -> list[ListedTrialResponse]:
        return [ListedTrialResponse.listing(listed) for listed in use_cases.list_trials.execute()]

    @router.get("/trials/{trial_id}")
    def read_trial(
        trial_id: UUID,
        use_cases: requested,
        period: PeriodName = "all",
        since: IntervalStart = None,
        until: IntervalEnd = None,
    ) -> TrialDetailResponse:
        command = ReadTrialCommand(trial_id, period, since, until)
        return TrialDetailResponse.of(use_cases.read_trial.execute(command))

    @router.get("/trials/{trial_id}/cycles")
    def list_trial_cycles(trial_id: UUID, use_cases: requested, page: int = 1) -> list[TrialCycleResponse]:
        command = ListTrialCyclesCommand(trial_id, page)
        return [TrialCycleResponse.of(cycle) for cycle in use_cases.list_trial_cycles.execute(command)]

    @router.post("/trials/{trial_id}/cancel")
    def cancel_trial(trial_id: UUID, use_cases: requested) -> TrialResponse:
        return TrialResponse.of(use_cases.cancel_trial.execute(trial_id))

    @router.delete("/trials/{trial_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_trial(trial_id: UUID, use_cases: requested) -> None:
        use_cases.delete_trial.execute(trial_id)

    @router.put("/model-cutoffs", status_code=status.HTTP_204_NO_CONTENT)
    def set_model_cutoff(body: ModelCutoffBody, use_cases: requested) -> None:
        use_cases.set_model_cutoff.execute(SetModelCutoffCommand(body.model, body.cutoff))

    return router
