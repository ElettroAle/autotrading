from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from typing import TypedDict

import requests
from hyperliquid.utils.constants import MAINNET_API_URL, TESTNET_API_URL
from hyperliquid.utils.error import ClientError, ServerError

from autotrading.adapters.outbound.hyperliquid.exchange import (
    MIN_ORDER_VALUE,
    TIMEOUT_SECONDS,
    HyperliquidSdkAdapter,
)
from autotrading.application.flows.errors import FlowExchangeUnavailableError, UniverseVolumesUnavailableError
from autotrading.domain.flows.asset_universe import AssetHistory, DailyVolume
from autotrading.domain.flows.risk_check import AssetLimits

SHAPE_ERRORS = (KeyError, TypeError, AttributeError)
UNAVAILABLE = (ClientError, ServerError, requests.RequestException, *SHAPE_ERRORS, ValueError, InvalidOperation)
DAILY = "1d"
MILLISECONDS = 1000


class _DailyCandle(TypedDict):
    """A daily candle as Hyperliquid answers it: open instant, closing price and volume in units of the asset."""

    t: int
    c: str
    v: str


class HyperliquidMarketsAdapter:
    """The assets Hyperliquid trades now and their limits, from its public metadata: no credentials (R1.1.1, R1.5.2)."""

    def __init__(
        self, base_url: str, sdk: HyperliquidSdkAdapter | None = None, timeout: float = TIMEOUT_SECONDS
    ) -> None:
        self._base_url = base_url
        self._sdk = sdk or HyperliquidSdkAdapter()
        self._timeout = timeout

    @classmethod
    def for_network(cls, *, testnet: bool, sdk: HyperliquidSdkAdapter | None = None) -> HyperliquidMarketsAdapter:
        return cls(TESTNET_API_URL if testnet else MAINNET_API_URL, sdk)

    @property
    def base_url(self) -> str:
        return self._base_url

    def tradable_assets(self) -> frozenset[str]:
        return frozenset(self._listed())

    def limits(self, asset: str) -> AssetLimits | None:
        """The maximum leverage of the asset from the metadata, the minimum order value of the exchange and the mid
        price of the asset, from one reading of the market (R1.5.2, R3.1.1).
        """
        try:
            info = self._sdk.info(self._base_url, self._timeout)
            entry = _listed_in(info.meta()).get(asset)
            if entry is None:
                return None
            return AssetLimits(int(str(entry["maxLeverage"])), MIN_ORDER_VALUE, _market_price(info.all_mids(), asset))
        except UNAVAILABLE as error:
            raise FlowExchangeUnavailableError from error

    def price_of(self, asset: str) -> Decimal:
        """The mid price of the asset now, for the quotas the account has no position of (R1.1.10)."""
        try:
            return _market_price(self._sdk.info(self._base_url, self._timeout).all_mids(), asset)
        except UNAVAILABLE as error:
            raise FlowExchangeUnavailableError from error

    def histories(self, days: int, today: date) -> tuple[AssetHistory, ...]:
        """The daily candles closed before today of every asset traded now, one request each, for the automatic
        universe (R7.2.4, ADR universo-automatico-degli-asset-per-volume): the first candle is the first day quoted
        within the days asked."""
        start = _milliseconds(_midnight(today - timedelta(days=days)))
        end = _milliseconds(_midnight(today))
        try:
            info = self._sdk.info(self._base_url, self._timeout)
            listed = _listed_in(info.meta())
            return tuple(
                _history_of(asset, info.candles_snapshot(asset, DAILY, start, end), end, today) for asset in listed
            )
        except UNAVAILABLE as error:
            raise UniverseVolumesUnavailableError from error

    def _listed(self) -> dict[str, Mapping[str, object]]:
        try:
            return _listed_in(self._sdk.info(self._base_url, self._timeout).meta())
        except (ClientError, ServerError, requests.RequestException, *SHAPE_ERRORS) as error:
            raise FlowExchangeUnavailableError from error


def _listed_in(meta: Mapping[str, list[Mapping[str, object]]]) -> dict[str, Mapping[str, object]]:
    """The assets not delisted, by name."""
    return {_name(asset): asset for asset in meta["universe"] if not asset.get("isDelisted", False)}


def _market_price(mids: Mapping[str, object], asset: str) -> Decimal:
    price = Decimal(str(mids[asset]))
    if not price > 0:
        raise FlowExchangeUnavailableError
    return price


def _name(asset: Mapping[str, object]) -> str:
    return str(asset["name"])


def _history_of(asset: str, candles: Sequence[_DailyCandle], end: int, today: date) -> AssetHistory:
    """The closed days of the asset; one quoted from today, without any, is as young as it can be."""
    days = tuple(_day_of(candle) for candle in candles if int(candle["t"]) < end)
    return AssetHistory(asset, days, days[0].day if days else today)


def _day_of(candle: _DailyCandle) -> DailyVolume:
    day = datetime.fromtimestamp(int(candle["t"]) / MILLISECONDS, UTC).date()
    return DailyVolume(day, Decimal(str(candle["c"])), Decimal(str(candle["v"])))


def _midnight(day: date) -> datetime:
    return datetime.combine(day, time(), UTC)


def _milliseconds(moment: datetime) -> int:
    return int(moment.timestamp() * MILLISECONDS)
