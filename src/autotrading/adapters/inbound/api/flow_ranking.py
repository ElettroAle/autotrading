from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from autotrading.adapters.inbound.api.amounts import amount_text
from autotrading.adapters.inbound.api.interval_query import IntervalEnd, IntervalStart, PeriodName
from autotrading.adapters.inbound.api.tenant_use_cases import TenantUseCases
from autotrading.application.flows.rank_flows import RankFlowsCommand
from autotrading.domain.flows.flow_ranking import FlowRanking

TWO_DECIMALS = Decimal("0.01")


class FlowRankingResponse(BaseModel):
    """A row of the ranking of the flows (R2.4.2): amounts as text (ADR 0018), percentages with two decimals, null
    when not available (ADR 0135).
    """

    flow_id: str
    flow_name: str
    return_percent: str | None
    max_drawdown_percent: str
    pnl: str
    total_fees: str
    win_rate_percent: str | None
    operations: int
    model_cost_usd: str
    model_calls_without_cost: int
    # How the flow decides: the kind, the model or the strategy, the preset of the strategy (R7.1.1).
    strategy_kind: str | None
    decider: str | None
    strategy_preset: str | None
    # A completed trial comes with its id and the period it replayed (R4.2.4).
    kind: str
    trial_id: str | None
    trial_since: datetime | None
    trial_until: datetime | None
    # The warning on the cutoff of the model of a trial (R4.2.5).
    potentially_tainted: bool
    cutoff_warning: str | None

    @classmethod
    def of(cls, ranking: FlowRanking) -> FlowRankingResponse:
        statistics, decider = ranking.statistics, ranking.decider
        return cls(
            flow_id=str(ranking.flow_id),
            flow_name=ranking.flow_name,
            return_percent=_optional_percent(ranking.return_percent),
            max_drawdown_percent=_percent(ranking.max_drawdown_percent),
            pnl=amount_text(statistics.net_pnl),
            total_fees=amount_text(statistics.total_fees),
            win_rate_percent=_optional_percent(statistics.win_rate_percent),
            operations=statistics.operations,
            model_cost_usd=amount_text(statistics.model_cost_usd),
            model_calls_without_cost=statistics.model_calls_without_cost,
            strategy_kind=None if decider is None else decider.kind.value,
            decider=None if decider is None else decider.name,
            strategy_preset=None if decider is None else decider.preset,
            kind=ranking.kind.value,
            trial_id=None if ranking.trial_id is None else str(ranking.trial_id),
            trial_since=ranking.trial_since,
            trial_until=ranking.trial_until,
            potentially_tainted=ranking.cutoff_notice.potentially_tainted,
            cutoff_warning=ranking.cutoff_notice.message,
        )


def flow_ranking_router(use_cases_of_request: Callable[..., TenantUseCases]) -> APIRouter:
    router = APIRouter(tags=["flussi"])

    @router.get("/flows/ranking")
    def rank_flows(
        use_cases: Annotated[TenantUseCases, Depends(use_cases_of_request)],
        period: PeriodName = "all",
        since: IntervalStart = None,
        until: IntervalEnd = None,
        include_trials: Annotated[bool, Query(description="anche le prove concluse, marcate")] = False,
    ) -> list[FlowRankingResponse]:
        command = RankFlowsCommand(period, since, until, include_trials)
        return [FlowRankingResponse.of(ranking) for ranking in use_cases.rank_flows.execute(command)]

    return router


def _percent(value: Decimal) -> str:
    return str(value.quantize(TWO_DECIMALS))


def _optional_percent(value: Decimal | None) -> str | None:
    return None if value is None else _percent(value)
