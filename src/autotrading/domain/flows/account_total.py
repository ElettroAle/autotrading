"""The flows of an account seen together (R2.2.9, ADR
vista-complessiva-del-conto-come-lettura-dalle-letture-registrate).

The total is the sum of its flows: the free balance of the account is no part of it.
"""

from bisect import bisect_right
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from operator import attrgetter
from uuid import UUID

from autotrading.domain.flows.account_activity import AccountPosition
from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.flow_results import FlowResults
from autotrading.domain.flows.flow_return import PERCENT_PLACES, FlowReturn
from autotrading.domain.flows.flow_state import ZERO, FlowState
from autotrading.domain.flows.trade_side import TradeSide

HUNDRED = Decimal(100)


@dataclass(frozen=True, slots=True)
class FlowShare:
    """A flow of the account as the total reads it: its state now and the curve of its values in the period."""

    flow_name: str
    state: FlowState
    curve: tuple[EquitySnapshot, ...]

    @property
    def gain(self) -> Decimal:
        """The gain in the period, as the results of the flow measure it."""
        return FlowResults.of(self.state, self.curve, 0).period_gain


@dataclass(frozen=True, slots=True)
class ValuePoint:
    instant: datetime
    value: Decimal


@dataclass(frozen=True, slots=True)
class FlowLine:
    """A flow of the account in the total: its value now, what it gained in the period, how much of the total it is,
    none when the total has no value, and its values in the period.
    """

    flow_id: UUID
    flow_name: str
    value: Decimal
    gain: Decimal
    weight_percent: Decimal | None
    points: tuple[ValuePoint, ...]

    @classmethod
    def of(cls, share: FlowShare, total_value: Decimal) -> FlowLine:
        value = share.state.total_value
        weight = None if total_value <= ZERO else (value / total_value * HUNDRED).quantize(PERCENT_PLACES)
        points = _recorded(share.curve)
        return cls(share.state.flow_id.value, share.flow_name, value, share.gain, weight, points)


@dataclass(frozen=True, slots=True)
class FlowHeldPosition:
    """What a flow holds on an asset, its quota when the asset is shared, with the stop in force of the position."""

    flow_id: UUID
    flow_name: str
    side: TradeSide
    size: Decimal
    entry_price: Decimal
    stop_price: Decimal | None
    unrealized_pnl: Decimal

    @classmethod
    def of(cls, share: FlowShare, position: AccountPosition) -> FlowHeldPosition:
        return cls(
            share.state.flow_id.value,
            share.flow_name,
            position.side,
            position.size,
            position.entry_price,
            share.state.exit_plan_of(position.asset).stop,
            position.unrealized_pnl,
        )


@dataclass(frozen=True, slots=True)
class AssetTotal:
    """What the flows hold on an asset: the long and the short exposure apart, their sum with its side, none when they
    cancel each other out, and what each flow holds.
    """

    asset: str
    side: TradeSide | None
    size: Decimal
    long_size: Decimal
    short_size: Decimal
    unrealized_pnl: Decimal
    quotas: tuple[FlowHeldPosition, ...]

    @classmethod
    def of(cls, asset: str, quotas: Sequence[FlowHeldPosition]) -> AssetTotal:
        long_size = _size_on(quotas, TradeSide.LONG)
        short_size = _size_on(quotas, TradeSide.SHORT)
        net = long_size - short_size
        side = None if net == ZERO else TradeSide.LONG if net > ZERO else TradeSide.SHORT
        pnl = sum((quota.unrealized_pnl for quota in quotas), ZERO)
        ordered = tuple(sorted(quotas, key=attrgetter("flow_name")))
        return cls(asset, side, abs(net), long_size, short_size, pnl, ordered)


@dataclass(frozen=True, slots=True)
class AccountTotal:
    """The flows of an account together: their value now, their gain in the period, in money and on their capital,
    the line of their value in time, each flow and the positions by asset.
    """

    currency: str
    value: Decimal
    gain: Decimal
    gain_percent: Decimal | None
    points: tuple[ValuePoint, ...]
    flows: tuple[FlowLine, ...]
    assets: tuple[AssetTotal, ...]

    @classmethod
    def of(cls, currency: str, shares: Iterable[FlowShare], now: datetime) -> AccountTotal:
        """`now` is the instant the states of the flows were read at."""
        ordered = tuple(sorted(shares, key=attrgetter("flow_name")))
        value = sum((share.state.total_value for share in ordered), ZERO)
        gain = sum((share.gain for share in ordered), ZERO)
        capital = sum((share.state.allocated_capital for share in ordered), ZERO)
        return cls(
            currency,
            value,
            gain,
            FlowReturn(capital, capital + gain).percent,
            _total_line(ordered, now),
            tuple(FlowLine.of(share, value) for share in ordered),
            _assets_of(ordered),
        )


def _recorded(curve: Sequence[EquitySnapshot]) -> tuple[ValuePoint, ...]:
    return tuple(ValuePoint(snapshot.planned_at, snapshot.equity) for snapshot in curve)


def _size_on(quotas: Sequence[FlowHeldPosition], side: TradeSide) -> Decimal:
    return sum((quota.size for quota in quotas if quota.side is side), ZERO)


def _assets_of(shares: Sequence[FlowShare]) -> tuple[AssetTotal, ...]:
    held: dict[str, list[FlowHeldPosition]] = {}
    for share in shares:
        for position in share.state.positions:
            held.setdefault(position.asset, []).append(FlowHeldPosition.of(share, position))
    return tuple(AssetTotal.of(asset, held[asset]) for asset in sorted(held))


def _total_line(shares: Sequence[FlowShare], now: datetime) -> tuple[ValuePoint, ...]:
    """At every instant a flow recorded, the sum of the last value known of every flow; before its first one a flow
    counts at it, so a flow that begins inside the period moves no line. No line without a recorded value.
    """
    if not any(share.curve for share in shares):
        return ()
    # The curve of the rule of the period ends at now only when the period reaches it: that says it for every flow.
    reaches_now = any(share.curve and share.curve[-1].planned_at == now for share in shares)
    lines = [line for line in (_values_of(share, now if reaches_now else None) for share in shares) if line]
    instants = sorted({point.instant for line in lines for point in line})
    return tuple(ValuePoint(instant, sum((_value_at(line, instant) for line in lines), ZERO)) for instant in instants)


def _values_of(share: FlowShare, read_at: datetime | None) -> tuple[ValuePoint, ...]:
    """A flow without recorded values in a period that reaches now is known at its value now alone."""
    if share.curve:
        return _recorded(share.curve)
    return () if read_at is None else (ValuePoint(read_at, share.state.total_value),)


def _value_at(line: Sequence[ValuePoint], instant: datetime) -> Decimal:
    known = bisect_right(line, instant, key=attrgetter("instant"))
    return line[max(known - 1, 0)].value
