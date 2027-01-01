from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from decimal import Decimal

import pytest
import requests
from eth_account.signers.local import LocalAccount
from hyperliquid.utils.constants import MAINNET_API_URL, TESTNET_API_URL
from hyperliquid.utils.error import ClientError, ServerError

from autotrading.adapters.outbound.hyperliquid.exchange import HyperliquidSdkAdapter
from autotrading.adapters.outbound.hyperliquid.markets import HyperliquidMarketsAdapter
from autotrading.application.flows.errors import FlowExchangeUnavailableError, UniverseVolumesUnavailableError
from autotrading.domain.flows.asset_universe import AssetHistory, DailyVolume
from autotrading.domain.flows.risk_check import AssetLimits

META = {
    "universe": [
        {"name": "BTC", "szDecimals": 5, "maxLeverage": 40},
        {"name": "ETH", "szDecimals": 4, "maxLeverage": 25},
        {"name": "MATIC", "szDecimals": 1, "maxLeverage": 20, "isDelisted": True},
    ]
}

MIDS = {"BTC": "60123.5", "ETH": "3100.0", "MATIC": "0.4"}


@dataclass
class FakeSdk(HyperliquidSdkAdapter):
    """Stands in for the official SDK: it answers the metadata the test decides, or fails as the test decides."""

    meta_answer: object = field(default_factory=lambda: META)
    mids_answer: object = field(default_factory=lambda: MIDS)
    failure: Exception | None = None
    mids_failure: Exception | None = None
    calls: list[tuple[str, tuple[object, ...]]] = field(default_factory=list)
    candles: dict[str, list[dict[str, object]]] = field(default_factory=dict)
    candles_failure: Exception | None = None

    def exchange(self, wallet: LocalAccount, base_url: str, account_address: str, timeout: float) -> FakeSdk:
        self.calls.append(("exchange", (wallet.address, base_url, account_address, timeout)))
        return self

    def info(self, base_url: str, timeout: float) -> FakeSdk:
        self.calls.append(("info", (base_url, timeout)))
        return self

    def meta(self) -> object:
        if self.failure is not None:
            raise self.failure
        return self.meta_answer

    def candles_snapshot(self, name: str, interval: str, start: int, end: int) -> object:
        self.calls.append(("candles_snapshot", (name, interval, start, end)))
        if self.candles_failure is not None:
            raise self.candles_failure
        return self.candles.get(name, [])

    def all_mids(self) -> object:
        self.calls.append(("all_mids", ()))
        if self.mids_failure is not None:
            raise self.mids_failure
        return self.mids_answer


def test_the_tradable_assets_are_those_listed_and_not_delisted() -> None:
    sdk = FakeSdk()

    assert HyperliquidMarketsAdapter("https://exchange.invalid", sdk, 3.0).tradable_assets() == {"BTC", "ETH"}
    assert sdk.calls == [("info", ("https://exchange.invalid", 3.0))]


@pytest.mark.parametrize(("testnet", "url"), [(True, TESTNET_API_URL), (False, MAINNET_API_URL)])
def test_the_markets_are_read_on_the_network_asked(*, testnet: bool, url: str) -> None:
    assert HyperliquidMarketsAdapter.for_network(testnet=testnet, sdk=FakeSdk()).base_url == url


@pytest.mark.parametrize(
    "failure",
    [
        ClientError(429, "rate limited", "too many requests", None),
        ServerError(502, "bad gateway"),
        requests.ConnectionError("unreachable"),
    ],
)
def test_an_exchange_that_does_not_answer_is_unavailable(failure: Exception) -> None:
    with pytest.raises(FlowExchangeUnavailableError):
        HyperliquidMarketsAdapter(TESTNET_API_URL, FakeSdk(failure=failure)).tradable_assets()


@pytest.mark.parametrize("meta", [{}, {"universe": [{"szDecimals": 5}]}, {"universe": [None]}, None])
def test_metadata_of_unexpected_shape_are_unavailable(meta: object) -> None:
    with pytest.raises(FlowExchangeUnavailableError):
        HyperliquidMarketsAdapter(TESTNET_API_URL, FakeSdk(meta_answer=meta)).tradable_assets()


def test_the_limits_of_an_asset_are_its_maximum_leverage_the_minimum_order_value_and_the_market_price() -> None:
    adapter = HyperliquidMarketsAdapter(TESTNET_API_URL, FakeSdk())

    assert adapter.limits("ETH") == AssetLimits(25, Decimal(10), Decimal("3100.0"))
    assert adapter.limits("BTC") == AssetLimits(40, Decimal(10), Decimal("60123.5"))


def test_the_limits_come_from_one_reading_of_the_market() -> None:
    sdk = FakeSdk()

    HyperliquidMarketsAdapter(TESTNET_API_URL, sdk, 3.0).limits("BTC")

    assert sdk.calls == [("info", (TESTNET_API_URL, 3.0)), ("all_mids", ())]


@pytest.mark.parametrize("mids", [{}, {"BTC": None}, {"BTC": "many"}, {"BTC": "0"}, {"BTC": "-1"}, None])
def test_a_market_price_of_unexpected_shape_is_unavailable(mids: object) -> None:
    adapter = HyperliquidMarketsAdapter(TESTNET_API_URL, FakeSdk(mids_answer=mids))

    with pytest.raises(FlowExchangeUnavailableError):
        adapter.limits("BTC")


def test_a_market_price_the_exchange_does_not_give_is_unavailable() -> None:
    adapter = HyperliquidMarketsAdapter(TESTNET_API_URL, FakeSdk(mids_failure=ServerError(502, "bad gateway")))

    with pytest.raises(FlowExchangeUnavailableError):
        adapter.limits("BTC")


@pytest.mark.parametrize("asset", ["DOGE", "MATIC"])
def test_an_asset_not_traded_has_no_limits(asset: str) -> None:
    assert HyperliquidMarketsAdapter(TESTNET_API_URL, FakeSdk()).limits(asset) is None


@pytest.mark.parametrize("leverage", [None, "many", ...])
def test_a_maximum_leverage_of_unexpected_shape_is_unavailable(leverage: object) -> None:
    entry: dict[str, object] = {"name": "BTC", "szDecimals": 5}
    if leverage is not ...:
        entry["maxLeverage"] = leverage
    adapter = HyperliquidMarketsAdapter(TESTNET_API_URL, FakeSdk(meta_answer={"universe": [entry]}))

    with pytest.raises(FlowExchangeUnavailableError):
        adapter.limits("BTC")


def test_limits_of_an_exchange_that_does_not_answer_are_unavailable() -> None:
    adapter = HyperliquidMarketsAdapter(TESTNET_API_URL, FakeSdk(failure=ServerError(502, "bad gateway")))

    with pytest.raises(FlowExchangeUnavailableError):
        adapter.limits("BTC")


TODAY = date(2025, 12, 22)


def daily(day: date, close: str, volume: str) -> dict[str, object]:
    opened = int(datetime.combine(day, time(), UTC).timestamp() * 1000)
    return {
        "t": opened,
        "T": opened + 86_399_999,
        "s": "X",
        "i": "1d",
        "o": close,
        "c": close,
        "h": close,
        "l": close,
        "v": volume,
        "n": 1,
    }


def test_the_histories_of_the_universe_are_the_closed_daily_candles_of_every_asset_traded() -> None:
    # R7.2.4: one request of daily candles per asset not delisted, from so many days before today to today.
    sdk = FakeSdk(
        candles={
            "BTC": [
                daily(date(2025, 12, 20), "100", "2"),
                daily(date(2025, 12, 21), "110", "3"),
                daily(TODAY, "1", "9"),
            ],
            "ETH": [],
        }
    )

    histories = HyperliquidMarketsAdapter("https://exchange.invalid", sdk).histories(7, TODAY)

    assert histories == (
        AssetHistory(
            "BTC",
            (
                DailyVolume(date(2025, 12, 20), Decimal(100), Decimal(2)),
                DailyVolume(date(2025, 12, 21), Decimal(110), Decimal(3)),
            ),
            date(2025, 12, 20),
        ),
        AssetHistory("ETH", (), TODAY),
    )
    start = int(datetime(2025, 12, 15, tzinfo=UTC).timestamp() * 1000)
    end = int(datetime(2025, 12, 22, tzinfo=UTC).timestamp() * 1000)
    assert ("candles_snapshot", ("BTC", "1d", start, end)) in sdk.calls
    assert not any(call[0] == "candles_snapshot" and call[1][0] == "MATIC" for call in sdk.calls)


@pytest.mark.parametrize(
    "failure",
    [ClientError(429, "rate limited", "too many requests", None), ServerError(502, "bad gateway"), KeyError("c")],
)
def test_candles_that_cannot_be_read_are_volumes_not_available(failure: Exception) -> None:
    sdk = FakeSdk(candles_failure=failure)

    with pytest.raises(UniverseVolumesUnavailableError, match="volumi non disponibili") as refusal:
        HyperliquidMarketsAdapter(TESTNET_API_URL, sdk).histories(7, TODAY)

    assert refusal.value.__cause__ is failure


def test_the_price_of_an_asset_is_its_mid_price() -> None:
    assert HyperliquidMarketsAdapter(TESTNET_API_URL, FakeSdk()).price_of("ETH") == Decimal("3100.0")


@pytest.mark.parametrize("mids", [{}, {"ETH": "many"}])
def test_a_price_of_unexpected_shape_is_unavailable(mids: object) -> None:
    with pytest.raises(FlowExchangeUnavailableError):
        HyperliquidMarketsAdapter(TESTNET_API_URL, FakeSdk(mids_answer=mids)).price_of("ETH")
