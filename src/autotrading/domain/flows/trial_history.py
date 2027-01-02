"""The past market a trial runs on, downloaded once at its start (ADR
candele-orarie-e-funding-scaricati-una-volta-per-la-prova).
"""

from bisect import bisect_left, bisect_right
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum

from autotrading.domain.flows.cycle_schedule import EPOCH

HOUR = timedelta(hours=1)
DAY = timedelta(days=1)


class CandleSpan(StrEnum):
    HOUR = "1h"
    DAY = "1d"

    @property
    def duration(self) -> timedelta:
        return HOUR if self is CandleSpan.HOUR else DAY


@dataclass(frozen=True, slots=True)
class TrialCandle:
    opened_at: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal


@dataclass(frozen=True, slots=True)
class TrialFunding:
    paid_at: datetime
    rate: Decimal


@dataclass(frozen=True, slots=True)
class TrialAssetRules:
    """What the exchange accepts on an asset today, which the trial applies to the past."""

    size_decimals: int
    max_leverage: int
    min_order_value: Decimal
    taker_fee_rate: Decimal
    maker_fee_rate: Decimal
    price_significant_figures: int | None = None
    price_decimals: int | None = None


@dataclass(frozen=True, slots=True)
class TrialAssetHistory:
    asset: str
    rules: TrialAssetRules
    hourly: tuple[TrialCandle, ...] = ()
    daily: tuple[TrialCandle, ...] = ()
    funding: tuple[TrialFunding, ...] = ()

    def closed(self, span: CandleSpan, at: datetime) -> tuple[TrialCandle, ...]:
        """The candles closed by the instant: nothing after it is ever seen (R4.2.2)."""
        candles = self.hourly if span is CandleSpan.HOUR else self.daily
        return candles[: bisect_right(candles, at - span.duration, key=_opened_at)]

    def closed_blocks(self, length: timedelta, at: datetime) -> tuple[TrialCandle, ...]:
        """The candles of a longer span, on the UTC grid, made of the hourly ones and closed by the instant: a block
        still forming, or with hours missing at its start, is left out.
        """
        blocks: dict[datetime, list[TrialCandle]] = {}
        for candle in self.closed(CandleSpan.HOUR, at):
            blocks.setdefault(candle.opened_at - (candle.opened_at - EPOCH) % length, []).append(candle)
        return tuple(
            _joined(opened_at, candles)
            for opened_at, candles in blocks.items()
            if opened_at + length <= at and candles[0].opened_at == opened_at
        )

    def between(self, since: datetime, until: datetime) -> tuple[TrialCandle, ...]:
        """The hourly candles that open at `since` or after it and before `until`."""
        first = bisect_left(self.hourly, since, key=_opened_at)
        return self.hourly[first : bisect_left(self.hourly, until, key=_opened_at)]

    def next_open(self, at: datetime) -> Decimal | None:
        """The price a market order sent at the instant gets: the open of the first candle from it on, else the last
        close known.
        """
        index = bisect_left(self.hourly, at, key=_opened_at)
        if index < len(self.hourly):
            return self.hourly[index].open
        return self.last_close(at)

    def last_close(self, at: datetime) -> Decimal | None:
        closed = self.closed(CandleSpan.HOUR, at)
        return closed[-1].close if closed else None

    def last_funding_rate(self, at: datetime) -> Decimal:
        index = bisect_right(self.funding, at, key=_paid_at)
        return self.funding[index - 1].rate if index else Decimal(0)

    def funding_between(self, since: datetime, until: datetime) -> tuple[TrialFunding, ...]:
        """The rates published after `since` and by `until`."""
        first = bisect_right(self.funding, since, key=_paid_at)
        return self.funding[first : bisect_right(self.funding, until, key=_paid_at)]


@dataclass(frozen=True, slots=True)
class TrialHistory:
    assets: Mapping[str, TrialAssetHistory]

    def of(self, asset: str) -> TrialAssetHistory | None:
        return self.assets.get(asset)


def _joined(opened_at: datetime, candles: list[TrialCandle]) -> TrialCandle:
    return TrialCandle(
        opened_at,
        candles[0].open,
        max(candle.high for candle in candles),
        min(candle.low for candle in candles),
        candles[-1].close,
        sum((candle.volume for candle in candles), Decimal(0)),
    )


def _opened_at(candle: TrialCandle) -> datetime:
    return candle.opened_at


def _paid_at(funding: TrialFunding) -> datetime:
    return funding.paid_at
