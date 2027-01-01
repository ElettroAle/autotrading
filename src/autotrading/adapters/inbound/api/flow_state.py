from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from autotrading.adapters.inbound.api.amounts import amount_text
from autotrading.adapters.inbound.api.flow_results import FlowResultsResponse
from autotrading.adapters.inbound.api.interval_query import IntervalEnd, IntervalStart
from autotrading.adapters.inbound.api.openings_suspension_response import OpeningsSuspensionResponse
from autotrading.adapters.inbound.api.reopening_block_response import ReopeningBlockResponse
from autotrading.adapters.inbound.api.tenant_use_cases import TenantUseCases
from autotrading.application.flows.read_flow_results import ReadFlowResultsCommand
from autotrading.domain.flows.account_activity import AccountPosition
from autotrading.domain.flows.flow_results import FlowResults
from autotrading.domain.flows.flow_return import FlowReturn
from autotrading.domain.flows.flow_state import FlowState
from autotrading.domain.flows.waiting_order import FlowWaitingOrder


class FlowPositionResponse(BaseModel):
    """An open position of the flow (R1.6.1, R2.2.4) with its exit plan in force (R3.1.1); the percent is absent for a
    position without margin, each level of the plan when the agent declared none. The largest profit the position
    reached is null unless the stop of the flow follows the price (R5.5.1).
    """

    asset: str
    side: str
    size: str
    leverage: str
    entry_price: str
    mark_price: str
    margin: str
    unrealized_pnl: str
    unrealized_pnl_percent: str | None
    target_price: str | None
    stop_price: str | None
    invalidation: str | None
    max_profit_reached: str | None
    # Whether the asset is shared with other flows of the account: the position is then the quota of this one (R1.1.10).
    shared: bool

    @classmethod
    def of(cls, position: AccountPosition, state: FlowState) -> FlowPositionResponse:
        percent = position.unrealized_pnl_percent
        plan = state.exit_plan_of(position.asset)
        return cls(
            asset=position.asset,
            side=position.side.value,
            size=amount_text(position.size),
            leverage=str(position.leverage),
            entry_price=amount_text(position.entry_price),
            mark_price=amount_text(position.mark_price),
            margin=amount_text(position.margin),
            unrealized_pnl=amount_text(position.unrealized_pnl),
            unrealized_pnl_percent=None if percent is None else amount_text(percent),
            target_price=_optional_amount(plan.target),
            stop_price=_optional_amount(plan.stop),
            invalidation=plan.invalidation,
            max_profit_reached=_optional_amount(state.max_profit_of(position.asset)),
            shared=position.asset in state.quotas.shared,
        )


class FlowWaitingOrderResponse(BaseModel):
    """An order at limit of the flow still waiting on the exchange: what it buys or sells, whether it opens or closes a
    position, at which price, how much of it the exchange executed so far and when its wait expires (R1.5.6).
    """

    asset: str
    side: str
    kind: str
    price: str
    size: str
    filled_size: str
    expires_at: datetime

    @classmethod
    def of(cls, order: FlowWaitingOrder) -> FlowWaitingOrderResponse:
        return cls(
            asset=order.asset,
            side=order.order_side,
            kind=order.kind,
            price=amount_text(order.price),
            size=amount_text(order.size),
            filled_size=amount_text(order.filled_size),
            expires_at=order.expires_at,
        )


class FlowStateResponse(BaseModel):
    """The state of a flow attributed from the exchange at the request (R1.6.1), with its results in the period asked
    for (R6.4.2), why its openings are suspended, null when they are not (R3.3.2), the openings blocked on a side
    after consecutive losses, none without the limit (R5.5.2), and its orders at limit still waiting, whose margin is
    out of the available liquidity (R1.5.6); amounts as strings (ADR 0018).
    """

    flow_id: UUID
    currency: str
    allocated_capital: str
    available_liquidity: str
    margin: str
    unrealized_pnl: str
    realized_pnl: str
    fees: str
    total_value: str
    # Compounded across the changes of the capital (R3.4.3); null when no return can be measured.
    return_percent: str | None
    positions: list[FlowPositionResponse]
    summary: FlowResultsResponse
    openings_suspension: OpeningsSuspensionResponse | None
    reopening_blocks: list[ReopeningBlockResponse]
    waiting_orders: list[FlowWaitingOrderResponse]

    @classmethod
    def of(cls, results: FlowResults) -> FlowStateResponse:
        state = results.state
        return cls(
            flow_id=state.flow_id.value,
            currency=state.currency,
            allocated_capital=amount_text(state.allocated_capital),
            available_liquidity=amount_text(state.available_liquidity),
            margin=amount_text(state.margin),
            unrealized_pnl=amount_text(state.unrealized_pnl),
            realized_pnl=amount_text(state.realized_pnl),
            fees=amount_text(state.fees),
            total_value=amount_text(state.total_value),
            return_percent=_optional_amount(FlowReturn.of(state).percent),
            positions=[FlowPositionResponse.of(position, state) for position in state.positions],
            summary=FlowResultsResponse.of(results),
            openings_suspension=OpeningsSuspensionResponse.of(results.openings_suspension),
            reopening_blocks=[ReopeningBlockResponse.of(block) for block in state.reopening_blocks],
            waiting_orders=[FlowWaitingOrderResponse.of(order) for order in state.waiting_orders],
        )


def flow_state_router(use_cases_of_request: Callable[..., TenantUseCases]) -> APIRouter:
    router = APIRouter(tags=["flussi"])

    @router.get("/flows/{flow_id}/state")
    def read_flow_state(
        flow_id: UUID,
        use_cases: Annotated[TenantUseCases, Depends(use_cases_of_request)],
        period: Annotated[str, Query(description="30m, 1h, 6h, 12h, 24h, 7d, 30d, all o range")] = "all",
        since: IntervalStart = None,
        until: IntervalEnd = None,
    ) -> FlowStateResponse:
        command = ReadFlowResultsCommand(flow_id, period, since, until)
        return FlowStateResponse.of(use_cases.read_flow_results.execute(command))

    return router


def _optional_amount(value: Decimal | None) -> str | None:
    return None if value is None else amount_text(value)
