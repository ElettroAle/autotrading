"""The past of the market from the info endpoint of the exchange, on a fake client of the SDK (R4.2.2,
ADR candele-orarie-e-funding-scaricati-una-volta-per-la-prova)."""

# The parameters the fake client leaves unused are those of the methods of the SDK.
# ruff: noqa: ARG002

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
import requests
from hyperliquid.utils.constants import MAINNET_API_URL
from hyperliquid.utils.error import ClientError

from autotrading.adapters.outbound.hyperliquid.composition import hyperliquid_adapters
from autotrading.adapters.outbound.hyperliquid.exchange import HyperliquidSdkAdapter
from autotrading.adapters.outbound.hyperliquid.trial_history import (
    FUNDING_PAGE,
    HyperliquidTrialMarketHistoryAdapter,
)
from autotrading.application.flows.errors import TrialHistoryUnavailableError
from autotrading.domain.flows.trial_history import CandleSpan

START = datetime(2026, 10, 1, tzinfo=UTC)
HOUR = timedelta(hours=1)


def milliseconds(at: datetime) -> int:
    return int(at.timestamp() * 1000)


def candle(at: datetime, close: str = "101") -> dict[str, object]:
    return {"t": milliseconds(at), "o": "100", "h": "102", "l": "99", "c": close, "v": "5"}


@dataclass
class FakeSdk(HyperliquidSdkAdapter):
    """Stands in for the info client of the official SDK: it answers what the test decides."""

    candles: list[dict[str, object]] = field(default_factory=list)
    rates: list[list[dict[str, object]]] = field(default_factory=list)
    failure: Exception | None = None
    asked: list[tuple[str, int]] = field(default_factory=list)

    def info(self, base_url: str, timeout: float) -> FakeSdk:
        assert base_url == MAINNET_API_URL
        if self.failure is not None:
            raise self.failure
        return self

    def meta(self) -> dict[str, object]:
        return {"universe": [{"name": "BTC", "szDecimals": 5, "maxLeverage": 40}, {"name": "OLD", "szDecimals": 0}]}

    def all_mids(self) -> dict[str, str]:
        return {"BTC": "60000"}

    def candles_snapshot(self, name: str, interval: str, start: int, end: int) -> list[dict[str, object]]:
        self.asked.append((f"{name} {interval}", start))
        return self.candles

    def funding_history(self, name: str, start: int, end: int) -> list[dict[str, object]]:
        self.asked.append((name, start))
        return self.rates.pop(0)


def adapter(sdk: FakeSdk, pauses: list[float] | None = None) -> HyperliquidTrialMarketHistoryAdapter:
    waits = [] if pauses is None else pauses
    return HyperliquidTrialMarketHistoryAdapter(sdk=sdk, pause=waits.append)


def test_the_rules_are_those_of_the_assets_quoted_today() -> None:
    rules = adapter(FakeSdk()).rules()
    assert list(rules) == ["BTC"]
    btc = rules["BTC"]
    assert (btc.size_decimals, btc.max_leverage, btc.min_order_value, btc.price_decimals) == (5, 40, Decimal(10), 1)
    assert btc.taker_fee_rate > btc.maker_fee_rate > 0


def test_only_the_candles_that_open_from_the_start_and_close_by_the_end_are_kept() -> None:
    sdk = FakeSdk(candles=[candle(START - HOUR), candle(START), candle(START + HOUR)])
    [kept] = adapter(sdk).candles("BTC", CandleSpan.HOUR, START, START + HOUR + timedelta(minutes=30))
    assert (kept.opened_at, kept.open, kept.high, kept.low, kept.close, kept.volume) == (
        START,
        Decimal(100),
        Decimal(102),
        Decimal(99),
        Decimal(101),
        Decimal(5),
    )
    assert sdk.asked == [("BTC 1h", milliseconds(START))]


def test_the_funding_is_read_page_after_page() -> None:
    first = [{"time": milliseconds(START + HOUR * hour), "fundingRate": "0.0001"} for hour in range(FUNDING_PAGE)]
    last = [{"time": milliseconds(START + HOUR * FUNDING_PAGE), "fundingRate": "0.0002"}]
    sdk = FakeSdk(rates=[first, last])
    rates = adapter(sdk).funding("BTC", START, START + timedelta(days=30))
    assert (len(rates), rates[-1].rate) == (FUNDING_PAGE + 1, Decimal("0.0002"))
    assert sdk.asked[1] == ("BTC", milliseconds(START + HOUR * (FUNDING_PAGE - 1)) + 1)


# The weights the exchange publishes: 20 a request, 2 for the mids, one more every 60 candles or 20 funding rates
# returned. Half of the 1200 a minute are 10 a second.


def test_the_rules_are_followed_by_the_wait_of_their_weight_and_of_the_metadata_of_the_client() -> None:
    pauses: list[float] = []
    adapter(FakeSdk(), pauses).rules()
    assert pauses == [6.0, 0.2]


@pytest.mark.parametrize(("rows", "wait"), [(0, 2.0), (1, 2.1), (60, 2.1), (61, 2.2), (5000, 10.4)])
def test_the_wait_after_the_candles_grows_with_the_rows_returned(rows: int, wait: float) -> None:
    pauses: list[float] = []
    sdk = FakeSdk(candles=[candle(START + HOUR * hour) for hour in range(rows)])
    adapter(sdk, pauses).candles("BTC", CandleSpan.HOUR, START, START + HOUR)
    assert pauses == [wait]


def test_the_wait_after_each_page_of_funding_grows_with_its_rows() -> None:
    full = [{"time": milliseconds(START + HOUR * hour), "fundingRate": "0.0001"} for hour in range(FUNDING_PAGE)]
    pauses: list[float] = []
    adapter(FakeSdk(rates=[full, full[:21]]), pauses).funding("BTC", START, START + timedelta(days=30))
    assert pauses == [4.5, 2.2]


@pytest.mark.parametrize("failure", [requests.ConnectionError(), KeyError("universe")])
def test_an_exchange_that_does_not_answer_or_answers_otherwise_is_the_error_of_the_history(failure: Exception) -> None:
    history = adapter(FakeSdk(failure=failure))
    for read in (
        history.rules,
        lambda: history.candles("BTC", CandleSpan.DAY, START, START),
        lambda: history.funding("BTC", START, START),
    ):
        with pytest.raises(TrialHistoryUnavailableError) as refusal:
            read()
        assert refusal.value.__cause__ is failure


@dataclass
class RefusingSdk(FakeSdk):
    status: int = 429
    requests_made: int = 0

    def candles_snapshot(self, name: str, interval: str, start: int, end: int) -> list[dict[str, object]]:
        self.requests_made += 1
        raise ClientError(self.status, None, "rifiuto", {})


def test_a_request_refused_for_the_limit_is_not_asked_again_and_fails_with_that_reason() -> None:
    sdk = RefusingSdk()
    with pytest.raises(TrialHistoryUnavailableError, match="troppe richieste") as refusal:
        adapter(sdk).candles("BTC", CandleSpan.HOUR, START, START + HOUR)
    assert sdk.requests_made == 1
    assert isinstance(refusal.value.__cause__, ClientError)
    assert not refusal.value.permanent


def test_another_refusal_does_not_name_the_limit() -> None:
    with pytest.raises(TrialHistoryUnavailableError) as refusal:
        adapter(RefusingSdk(status=400)).candles("BTC", CandleSpan.HOUR, START, START + HOUR)
    assert "troppe richieste" not in str(refusal.value)


def test_the_composition_reads_the_mainnet() -> None:
    *_, history = hyperliquid_adapters()
    assert history.base_url == MAINNET_API_URL
