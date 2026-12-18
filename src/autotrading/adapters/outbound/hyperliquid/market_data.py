from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import TypedDict

import requests
from hyperliquid.info import Info
from hyperliquid.utils.constants import MAINNET_API_URL, TESTNET_API_URL
from hyperliquid.utils.error import ClientError, ServerError

from autotrading.adapters.outbound.hyperliquid.exchange import TIMEOUT_SECONDS, HyperliquidSdkAdapter
from autotrading.application.sources.errors import SourceUnavailableError, TimeframeNotSupportedError
from autotrading.domain.sources.candle import Candle
from autotrading.domain.sources.forecast import FORECAST
from autotrading.domain.sources.market_snapshot import MarketSnapshot
from autotrading.domain.sources.price_forecast import PricePoint
from autotrading.domain.sources.regime_data import REGIME_PARAMETERS
from autotrading.domain.sources.source_adapter_declaration import SourceAdapterDeclaration
from autotrading.domain.sources.timeframe import Timeframe


class _Candle(TypedDict):
    """A candle as Hyperliquid answers it; a wrong shape fails while it is read."""

    t: int
    T: int
    c: str
    v: str
    h: str
    l: str  # noqa: E741 - the name Hyperliquid gives the low of the candle


# The current values of an asset in its context, as Hyperliquid names them: an asset it no longer trades keeps its row
# without some of them.
MARK_PRICE, MID_PRICE, OPEN_INTEREST, FUNDING = "markPx", "midPx", "openInterest", "funding"
type _AssetContext = Mapping[str, str | None]

MINUTES_PER_HOUR = 60
MINUTES_PER_DAY = 24 * MINUTES_PER_HOUR
# Hyperliquid keeps only the most recent 5000 candles of each interval (info endpoint, candleSnapshot).
KEPT_CANDLES = 5000
# The candle intervals of candleSnapshot by their span in minutes; the monthly one (1M) has no fixed span.
CANDLE_INTERVALS = {
    1: "1m",
    3: "3m",
    5: "5m",
    15: "15m",
    30: "30m",
    60: "1h",
    120: "2h",
    240: "4h",
    480: "8h",
    720: "12h",
    MINUTES_PER_DAY: "1d",
    3 * MINUTES_PER_DAY: "3d",
    7 * MINUTES_PER_DAY: "1w",
}
# A time range answers in pages: the next page starts after the last candle received.
MAX_PAGES = 20
MILLISECONDS = 1000
DAY = CANDLE_INTERVALS[MINUTES_PER_DAY]
# Never coarser than one hour: the 15-minute forecast would become a fraction of a step (ADR 0043).
INTERVALS = tuple((minutes, name) for minutes, name in CANDLE_INTERVALS.items() if minutes <= MINUTES_PER_HOUR)
MARKET_DATA = "dati di mercato di Hyperliquid"
# The adapter of the indicators and of the pivots (R4.1.1): the candles of the past stay on the info endpoint.
DECLARATION = SourceAdapterDeclaration(
    "Hyperliquid",
    "Dati di mercato pubblici di Hyperliquid: candele chiuse, mark price, open interest e funding rate.",
    (),
    (),
    offers_history=True,
)
# The same adapter for the indicators, with the parameters of the regime data, which the pivots do not have (R5.5.4).
INDICATORS_DECLARATION = replace(DECLARATION, parameters=REGIME_PARAMETERS)
# An exchange that refuses, does not answer or answers in another shape: the source is absent from the cycle.
UNAVAILABLE = (ClientError, ServerError, requests.RequestException, KeyError, TypeError, InvalidOperation)


class HyperliquidPriceHistoryAdapter:
    """Closing prices of the exchange from its public candles, without credentials (R1.3.5, ADR 0043)."""

    def __init__(
        self, base_url: str, sdk: HyperliquidSdkAdapter | None = None, timeout: float = TIMEOUT_SECONDS
    ) -> None:
        self._base_url = base_url
        self._sdk = sdk or HyperliquidSdkAdapter()
        self._timeout = timeout

    @classmethod
    def for_network(cls, *, testnet: bool, sdk: HyperliquidSdkAdapter | None = None) -> HyperliquidPriceHistoryAdapter:
        return cls(TESTNET_API_URL if testnet else MAINNET_API_URL, sdk)

    @property
    def base_url(self) -> str:
        return self._base_url

    def history(self, asset: str, days: int, now: datetime) -> Sequence[PricePoint]:
        return self._points(asset, days, now, interval_for(days))

    def daily_history(self, asset: str, days: int, now: datetime) -> Sequence[PricePoint]:
        """The daily candles of the long horizons (ADR orizzonti-lunghi-del-forecast): 1000 days stay within the
        candles the exchange keeps.
        """
        return self._points(asset, days, now, (MINUTES_PER_DAY, DAY))

    def _points(self, asset: str, days: int, now: datetime, interval: tuple[int, str]) -> list[PricePoint]:
        try:
            info = self._sdk.info(self._base_url, self._timeout)
            return [_point_of(candle, now) for candle in _all_pages(info, asset, days, now, interval)]
        except (*UNAVAILABLE, ValueError) as error:
            raise SourceUnavailableError(FORECAST.name) from error

    def current_price(self, asset: str) -> Decimal:
        try:
            mids = self._sdk.info(self._base_url, self._timeout).all_mids()
            return Decimal(mids[asset])
        except UNAVAILABLE as error:
            raise SourceUnavailableError(FORECAST.name) from error


def interval_for(days: int) -> tuple[int, str]:
    """The finest interval whose candles over the requested days are all still kept by the exchange."""
    for minutes, name in INTERVALS:
        if days * MINUTES_PER_DAY / minutes <= KEPT_CANDLES:
            return minutes, name
    return INTERVALS[-1]


def _all_pages(info: Info, asset: str, days: int, now: datetime, candles_of: tuple[int, str]) -> list[_Candle]:
    minutes, interval = candles_of
    step = minutes * 60 * MILLISECONDS
    end = _milliseconds(now)
    page_start = _milliseconds(now - timedelta(days=days))
    candles: list[_Candle] = []
    for _ in range(MAX_PAGES):
        page = info.candles_snapshot(asset, interval, page_start, end)
        if not page:
            return candles
        candles.extend(page)
        page_start = int(page[-1]["t"]) + step
        if page_start > end:
            return candles
    return candles


def _point_of(candle: _Candle, now: datetime) -> PricePoint:
    # The candle still open closes in the future: its close so far is the price of now.
    closes_at = datetime.fromtimestamp(int(candle["T"]) / MILLISECONDS, UTC)
    return PricePoint(min(closes_at, now), Decimal(str(candle["c"])))


def _milliseconds(moment: datetime) -> int:
    return int(moment.timestamp() * MILLISECONDS)


class HyperliquidMarketDataAdapter:
    """Candles, current values and previous day of an asset from the public info endpoint (R1.3.3, R1.3.4, ADR 0057).

    The candle still open is left out: its close and its volume change until it closes.
    """

    def __init__(
        self, base_url: str, sdk: HyperliquidSdkAdapter | None = None, timeout: float = TIMEOUT_SECONDS
    ) -> None:
        self._base_url = base_url
        self._sdk = sdk or HyperliquidSdkAdapter()
        self._timeout = timeout

    @classmethod
    def for_network(cls, *, testnet: bool, sdk: HyperliquidSdkAdapter | None = None) -> HyperliquidMarketDataAdapter:
        return cls(TESTNET_API_URL if testnet else MAINNET_API_URL, sdk)

    @property
    def base_url(self) -> str:
        return self._base_url

    def declaration(self) -> SourceAdapterDeclaration:
        return DECLARATION

    def indicators_declaration(self) -> SourceAdapterDeclaration:
        return INDICATORS_DECLARATION

    def timeframes(self) -> Sequence[Timeframe]:
        return tuple(Timeframe(minutes) for minutes in CANDLE_INTERVALS)

    def candles(self, asset: str, timeframe: Timeframe, count: int, now: datetime) -> Sequence[Candle]:
        interval = CANDLE_INTERVALS.get(timeframe.minutes)
        if interval is None:
            raise TimeframeNotSupportedError(timeframe.minutes)
        end = _milliseconds(now)
        start = _milliseconds(now - timedelta(minutes=timeframe.minutes * (count + 1)))
        try:
            page = self._info().candles_snapshot(asset, interval, start, end)
            closed = [_candle_of(candle) for candle in page if int(candle["T"]) < end]
        except (*UNAVAILABLE, ValueError) as error:
            raise SourceUnavailableError(MARKET_DATA) from error
        return closed[-count:]

    def snapshots(self) -> Mapping[str, MarketSnapshot]:
        """The current values of every asset of the exchange from one request (ADR
        valori-correnti-del-mercato-letti-una-volta-per-raccolta)."""
        try:
            meta, contexts = self._info().meta_and_asset_ctxs()
            listed = zip((market["name"] for market in meta["universe"]), contexts, strict=True)
            return {name: _snapshot_of(context) for name, context in listed if _has_current_values(context)}
        except (*UNAVAILABLE, ValueError) as error:
            raise SourceUnavailableError(MARKET_DATA) from error

    def snapshot(self, asset: str) -> MarketSnapshot:
        snapshots = self.snapshots()
        if asset not in snapshots:
            raise SourceUnavailableError(MARKET_DATA)
        return snapshots[asset]

    def _info(self) -> Info:
        return self._sdk.info(self._base_url, self._timeout)


def _candle_of(candle: _Candle) -> Candle:
    closed_at = datetime.fromtimestamp((int(candle["T"]) + 1) / MILLISECONDS, UTC)
    return Candle(
        closed_at,
        Decimal(str(candle["c"])),
        Decimal(str(candle["v"])),
        Decimal(str(candle["h"])),
        Decimal(str(candle["l"])),
    )


def _has_current_values(context: _AssetContext) -> bool:
    return all(
        name in context and context[name] is not None for name in (MARK_PRICE, MID_PRICE, OPEN_INTEREST, FUNDING)
    )


def _snapshot_of(context: _AssetContext) -> MarketSnapshot:
    return MarketSnapshot(
        price=Decimal(str(context[MARK_PRICE])),
        mid=Decimal(str(context[MID_PRICE])),
        open_interest=Decimal(str(context[OPEN_INTEREST])),
        funding_rate=Decimal(str(context[FUNDING])),
    )
