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
from autotrading.application.flows.read_account_total import ReadAccountTotalCommand
from autotrading.domain.flows.account_total import (
    AccountTotal,
    AssetTotal,
    FlowHeldPosition,
    FlowLine,
    ValuePoint,
)


class ValuePointResponse(BaseModel):
    instant: datetime
    value: str

    @classmethod
    def of(cls, point: ValuePoint) -> ValuePointResponse:
        return cls(instant=point.instant, value=amount_text(point.value))


class AccountFlowShareResponse(BaseModel):
    """A flow in the total of its account: value now, gain in the period, weight on the total, null when the total has
    no value, and its values in the period.
    """

    flow_id: UUID
    flow_name: str
    value: str
    gain: str
    weight_percent: str | None
    points: list[ValuePointResponse]

    @classmethod
    def of(cls, line: FlowLine) -> AccountFlowShareResponse:
        return cls(
            flow_id=line.flow_id,
            flow_name=line.flow_name,
            value=amount_text(line.value),
            gain=amount_text(line.gain),
            weight_percent=_percent_text(line.weight_percent),
            points=[ValuePointResponse.of(point) for point in line.points],
        )


class FlowHeldPositionResponse(BaseModel):
    flow_id: UUID
    flow_name: str
    side: str
    size: str
    entry_price: str
    stop_price: str | None
    unrealized_pnl: str

    @classmethod
    def of(cls, held: FlowHeldPosition) -> FlowHeldPositionResponse:
        return cls(
            flow_id=held.flow_id,
            flow_name=held.flow_name,
            side=held.side.value,
            size=amount_text(held.size),
            entry_price=amount_text(held.entry_price),
            stop_price=None if held.stop_price is None else amount_text(held.stop_price),
            unrealized_pnl=amount_text(held.unrealized_pnl),
        )


class AssetTotalResponse(BaseModel):
    """What the flows hold on an asset: long and short apart, their sum without a side when they cancel out."""

    asset: str
    side: str | None
    size: str
    long_size: str
    short_size: str
    unrealized_pnl: str
    quotas: list[FlowHeldPositionResponse]

    @classmethod
    def of(cls, asset: AssetTotal) -> AssetTotalResponse:
        return cls(
            asset=asset.asset,
            side=None if asset.side is None else asset.side.value,
            size=amount_text(asset.size),
            long_size=amount_text(asset.long_size),
            short_size=amount_text(asset.short_size),
            unrealized_pnl=amount_text(asset.unrealized_pnl),
            quotas=[FlowHeldPositionResponse.of(held) for held in asset.quotas],
        )


class AccountTotalResponse(BaseModel):
    """The flows of an account together (R2.2.9): amounts as texts without trailing zeros (ADR 0018), the percent of
    the gain on the capital of the flows, null without capital.
    """

    currency: str
    value: str
    gain: str
    gain_percent: str | None
    points: list[ValuePointResponse]
    flows: list[AccountFlowShareResponse]
    assets: list[AssetTotalResponse]

    @classmethod
    def of(cls, total: AccountTotal) -> AccountTotalResponse:
        return cls(
            currency=total.currency,
            value=amount_text(total.value),
            gain=amount_text(total.gain),
            gain_percent=_percent_text(total.gain_percent),
            points=[ValuePointResponse.of(point) for point in total.points],
            flows=[AccountFlowShareResponse.of(line) for line in total.flows],
            assets=[AssetTotalResponse.of(asset) for asset in total.assets],
        )


def _percent_text(percent: Decimal | None) -> str | None:
    return None if percent is None else str(percent)


def account_total_router(use_cases_of_request: Callable[..., TenantUseCases]) -> APIRouter:
    router = APIRouter(tags=["conti"])

    @router.get("/accounts/{account_id}/total")
    def read_account_total(
        account_id: UUID,
        use_cases: Annotated[TenantUseCases, Depends(use_cases_of_request)],
        period: Annotated[str, Query(description="30m, 1h, 6h, 12h, 24h, 7d, 30d, all o range")] = "all",
        since: IntervalStart = None,
        until: IntervalEnd = None,
    ) -> AccountTotalResponse:
        command = ReadAccountTotalCommand(account_id, period, since, until)
        return AccountTotalResponse.of(use_cases.read_account_total.execute(command))

    return router
