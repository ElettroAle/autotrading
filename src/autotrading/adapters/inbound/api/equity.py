from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from autotrading.adapters.inbound.api.amounts import amount_text
from autotrading.adapters.inbound.api.interval_query import IntervalEnd, IntervalStart
from autotrading.adapters.inbound.api.tenant_use_cases import TenantUseCases
from autotrading.application.flows.read_flow_equity import ReadFlowEquityCommand
from autotrading.domain.flows.equity_curve import EquityPoint
from autotrading.domain.flows.equity_snapshot import FlowEquity

TWO_DECIMALS = Decimal("0.01")


class EquityPointResponse(BaseModel):
    """A point of the curve: its equity and how much it moved from the first point of the period, in percent with two
    decimals, null when the first point has no equity (ADR 0137), and whether a cycle recorded it (R2.2.8).
    """

    planned_at: datetime
    equity: str
    change_percent: str | None
    cycle: bool

    @classmethod
    def of(cls, equity: FlowEquity, point: EquityPoint) -> EquityPointResponse:
        change = equity.change_percent(point)
        return cls(
            planned_at=point.instant,
            equity=amount_text(point.equity),
            change_percent=percent_change_text(change),
            cycle=point.cycle,
        )


def percent_change_text(percent: Decimal | None) -> str | None:
    # A change of nothing from a negative equity is a negative zero, which reads as a loss.
    return None if percent is None else str(percent.quantize(TWO_DECIMALS) + 0)


class FlowEquityResponse(BaseModel):
    """The equity curve of a flow: a point for each cycle, from the oldest, and the capital it is judged against
    (R2.2.3), with the values read between the cycles when asked in detail (R2.2.8); amounts as text without trailing
    zeros (ADR 0018).
    """

    initial_capital: str | None
    points: list[EquityPointResponse]

    @classmethod
    def of(cls, equity: FlowEquity) -> FlowEquityResponse:
        return cls(
            initial_capital=None if equity.initial_capital is None else amount_text(equity.initial_capital),
            points=[EquityPointResponse.of(equity, point) for point in equity.points],
        )


def equity_router(use_cases_of_request: Callable[..., TenantUseCases]) -> APIRouter:
    router = APIRouter(tags=["flussi"])

    @router.get("/flows/{flow_id}/equity")
    def read_flow_equity(  # noqa: PLR0913, PLR0917 - the query parameters of the route
        flow_id: UUID,
        use_cases: Annotated[TenantUseCases, Depends(use_cases_of_request)],
        period: Annotated[str, Query(description="30m, 1h, 6h, 12h, 24h, 7d, 30d, all o range")] = "all",
        since: IntervalStart = None,
        until: IntervalEnd = None,
        detail: Annotated[bool, Query(description="anche i valori fra un ciclo e l'altro, al più 1000 punti")] = False,
    ) -> FlowEquityResponse:
        command = ReadFlowEquityCommand(flow_id, period, since, until, detailed=detail)
        return FlowEquityResponse.of(use_cases.read_flow_equity.execute(command))

    return router
