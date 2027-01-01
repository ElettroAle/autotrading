"""The total of an account as the reading tool answers it, with the fields and the texts of the API (R2.2.9)."""

from dataclasses import dataclass

from autotrading.adapters.inbound.mcp.formats import amount_text, instant_text, optional_amount, optional_percent
from autotrading.domain.flows.account_total import (
    AccountTotal,
    AssetTotal,
    FlowHeldPosition,
    FlowLine,
    ValuePoint,
)


@dataclass(frozen=True, slots=True)
class ValuePointView:
    instant: str
    value: str

    @classmethod
    def of(cls, point: ValuePoint) -> ValuePointView:
        return cls(instant_text(point.instant), amount_text(point.value))


@dataclass(frozen=True, slots=True)
class AccountFlowView:
    flow_id: str
    flow_name: str
    value: str
    gain: str
    weight_percent: str | None
    points: list[ValuePointView]

    @classmethod
    def of(cls, line: FlowLine) -> AccountFlowView:
        return cls(
            str(line.flow_id),
            line.flow_name,
            amount_text(line.value),
            amount_text(line.gain),
            optional_percent(line.weight_percent),
            [ValuePointView.of(point) for point in line.points],
        )


@dataclass(frozen=True, slots=True)
class FlowHeldPositionView:
    flow_id: str
    flow_name: str
    side: str
    size: str
    entry_price: str
    stop_price: str | None
    unrealized_pnl: str

    @classmethod
    def of(cls, held: FlowHeldPosition) -> FlowHeldPositionView:
        return cls(
            str(held.flow_id),
            held.flow_name,
            held.side.value,
            amount_text(held.size),
            amount_text(held.entry_price),
            optional_amount(held.stop_price),
            amount_text(held.unrealized_pnl),
        )


@dataclass(frozen=True, slots=True)
class AssetTotalView:
    asset: str
    side: str | None
    size: str
    long_size: str
    short_size: str
    unrealized_pnl: str
    quotas: list[FlowHeldPositionView]

    @classmethod
    def of(cls, asset: AssetTotal) -> AssetTotalView:
        return cls(
            asset.asset,
            None if asset.side is None else asset.side.value,
            amount_text(asset.size),
            amount_text(asset.long_size),
            amount_text(asset.short_size),
            amount_text(asset.unrealized_pnl),
            [FlowHeldPositionView.of(held) for held in asset.quotas],
        )


@dataclass(frozen=True, slots=True)
class AccountTotalView:
    currency: str
    value: str
    gain: str
    gain_percent: str | None
    points: list[ValuePointView]
    flows: list[AccountFlowView]
    assets: list[AssetTotalView]

    @classmethod
    def of(cls, total: AccountTotal) -> AccountTotalView:
        return cls(
            total.currency,
            amount_text(total.value),
            amount_text(total.gain),
            optional_percent(total.gain_percent),
            [ValuePointView.of(point) for point in total.points],
            [AccountFlowView.of(line) for line in total.flows],
            [AssetTotalView.of(asset) for asset in total.assets],
        )
