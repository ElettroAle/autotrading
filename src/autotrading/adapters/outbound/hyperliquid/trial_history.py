"""The past of the market for the trials: public candles, funding rates and asset rules, without credentials (R4.2.2,
ADR candele-orarie-e-funding-scaricati-una-volta-per-la-prova).
"""

import math
import time
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from decimal import Decimal
from functools import partial
from typing import cast

from hyperliquid.info import Info
from hyperliquid.utils.constants import MAINNET_API_URL
from hyperliquid.utils.error import ClientError
from hyperliquid.utils.types import Meta

from autotrading.adapters.outbound.hyperliquid.exchange import TIMEOUT_SECONDS, HyperliquidSdkAdapter
from autotrading.adapters.outbound.hyperliquid.market_data import UNAVAILABLE
from autotrading.adapters.outbound.hyperliquid.orders import _market_of, _rates_of
from autotrading.application.flows.errors import TrialHistoryUnavailableError
from autotrading.domain.errors import AutotradingError
from autotrading.domain.flows.trial_history import CandleSpan, TrialAssetRules, TrialCandle, TrialFunding

MARKET = "candele e funding di Hyperliquid"
MILLISECONDS = 1000
# The info endpoint answers at most this many funding rates, the oldest first.
FUNDING_PAGE = 500
# The weights the exchange publishes for its info endpoint (rate-limits page): a base one for each request, and one more
# every so many rows returned.
MIDS_WEIGHT = 2
REQUEST_WEIGHT = 20
CANDLES_PER_WEIGHT = 60
RATES_PER_WEIGHT = 20
# The client of the SDK reads meta and spotMeta on its own, at most once an hour: every trial counts them once.
METADATA_WEIGHT = 2 * REQUEST_WEIGHT
# Half of the 1200 a minute the exchange allows, so that the cycles of the flows do not feel a trial.
WEIGHT_PER_SECOND = 600 / 60
TOO_MANY_REQUESTS = 429
REFUSED_FOR_THE_LIMIT = f"{MARKET}: l'exchange ha rifiutato per troppe richieste"
MARKET_ERRORS = (*UNAVAILABLE, ValueError, ArithmeticError, AutotradingError)


class HyperliquidTrialMarketHistoryAdapter:
    def __init__(
        self,
        base_url: str = MAINNET_API_URL,
        sdk: HyperliquidSdkAdapter | None = None,
        timeout: float = TIMEOUT_SECONDS,
        pause: Callable[[float], None] = time.sleep,
    ) -> None:
        self._base_url = base_url
        self._sdk = sdk or HyperliquidSdkAdapter()
        self._timeout = timeout
        self._pause = pause

    @property
    def base_url(self) -> str:
        return self._base_url

    def rules(self) -> Mapping[str, TrialAssetRules]:
        try:
            universe = self._asked(_meta, _meta_weight)["universe"]
            mids = self._asked(_all_mids, _mids_weight)
            names = (str(asset["name"]) for asset in universe)
            return frozendict({name: _rules_of(name, universe, mids) for name in names if name in mids})
        except MARKET_ERRORS as error:
            raise TrialHistoryUnavailableError(_reason_of(error)) from error

    def candles(self, asset: str, span: CandleSpan, since: datetime, until: datetime) -> tuple[TrialCandle, ...]:
        """One request holds every candle the exchange keeps of an interval (5000)."""
        try:
            start, end = _milliseconds(since), _milliseconds(until)
            page = self._asked(lambda info: info.candles_snapshot(asset, span.value, start, end), _candles_weight)
            candles = (_candle_of(candle) for candle in page)
            return tuple(
                each for each in candles if since <= each.opened_at and each.opened_at + span.duration <= until
            )
        except MARKET_ERRORS as error:
            raise TrialHistoryUnavailableError(_reason_of(error)) from error

    def funding(self, asset: str, since: datetime, until: datetime) -> tuple[TrialFunding, ...]:
        rates: list[TrialFunding] = []
        start, end = _milliseconds(since), _milliseconds(until)
        try:
            while True:
                history = self._asked(partial(_funding_page, asset, start, end), _funding_weight)
                page = _rates_of(history)
                rates.extend(TrialFunding(each.paid_at, each.rate) for each in page)
                if len(history) < FUNDING_PAGE:
                    return tuple(rates)
                start = int(str(history[-1]["time"])) + 1
        except MARKET_ERRORS as error:
            raise TrialHistoryUnavailableError(_reason_of(error)) from error

    def _asked[A](self, read: Callable[[Info], A], weight_of: Callable[[A], int]) -> A:
        """One request, never asked again, followed by the wait its weight takes of the limit."""
        answer = read(self._sdk.info(self._base_url, self._timeout))
        self._pause(weight_of(answer) / WEIGHT_PER_SECOND)
        return answer


def _reason_of(error: Exception) -> str:
    refused = isinstance(error, ClientError) and error.status_code == TOO_MANY_REQUESTS
    return REFUSED_FOR_THE_LIMIT if refused else MARKET


def _meta_weight(_: Meta) -> int:
    return METADATA_WEIGHT + REQUEST_WEIGHT


def _mids_weight(_: Mapping[str, object]) -> int:
    return MIDS_WEIGHT


def _candles_weight(page: list[Mapping[str, object]]) -> int:
    return REQUEST_WEIGHT + math.ceil(len(page) / CANDLES_PER_WEIGHT)


def _funding_weight(page: list[Mapping[str, object]]) -> int:
    return REQUEST_WEIGHT + math.ceil(len(page) / RATES_PER_WEIGHT)


def _meta(info: Info) -> Meta:
    return info.meta()


def _all_mids(info: Info) -> Mapping[str, object]:
    return cast("Mapping[str, object]", info.all_mids())


def _funding_page(asset: str, start: int, end: int, info: Info) -> list[Mapping[str, object]]:
    return cast("list[Mapping[str, object]]", info.funding_history(asset, start, end))


def _rules_of(name: str, universe: list[Mapping[str, object]], mids: Mapping[str, object]) -> TrialAssetRules:
    market = _market_of(name, universe, mids)
    return TrialAssetRules(
        market.size_decimals,
        market.max_leverage,
        market.min_order_value,
        market.taker_fee_rate,
        market.maker_fee_rate,
        market.price_significant_figures,
        market.price_decimals,
    )


def _candle_of(candle: Mapping[str, object]) -> TrialCandle:
    return TrialCandle(
        datetime.fromtimestamp(int(str(candle["t"])) / MILLISECONDS, UTC),
        Decimal(str(candle["o"])),
        Decimal(str(candle["h"])),
        Decimal(str(candle["l"])),
        Decimal(str(candle["c"])),
        Decimal(str(candle["v"])),
    )


def _milliseconds(moment: datetime) -> int:
    return int(moment.timestamp() * MILLISECONDS)
