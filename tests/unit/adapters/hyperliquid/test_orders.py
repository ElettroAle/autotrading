from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
import requests
from eth_account import Account as EthereumAccount
from eth_account.signers.local import LocalAccount
from hyperliquid.utils.constants import MAINNET_API_URL, TESTNET_API_URL
from hyperliquid.utils.error import ClientError, ServerError

from autotrading.adapters.outbound.hyperliquid.exchange import (
    INVALID_KEY_MESSAGE,
    MISSING_FIELD_MESSAGE,
    TIMEOUT_SECONDS,
    HyperliquidSdkAdapter,
)
from autotrading.adapters.outbound.hyperliquid.orders import HyperliquidOrderExchangeAdapter
from autotrading.application.orders.errors import (
    ExchangeRejectedOrderError,
    OrderExchangeUnavailableError,
    OrderNotAcknowledgedError,
)
from autotrading.domain.margin_mode import MarginMode
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.execution import Execution
from autotrading.domain.orders.funding_rate import HourlyFundingRate
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.limit_order import LimitOrder, LimitOrderState
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.market_depth import DepthLevel, MarketDepth
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.slippage import Slippage
from autotrading.domain.orders.traded_range import TradedRange, TradedSpan
from autotrading.domain.orders.trading_access import TradingAccess
from tests.support.recorded_answers import RecordedInfoSdk, RecordedService

BASE_URL = "https://api.hyperliquid-testnet.xyz"
WALLET = EthereumAccount.create()
ADDRESS = "0xAbCdEf0000000000000000000000000000000001"
ACCESS = TradingAccess("Hyperliquid", {"account_address": ADDRESS, "secret_key": WALLET.key.hex()})
OID = 77747314
META = {
    "universe": [
        {"name": "BTC", "szDecimals": 5, "maxLeverage": 40},
        {"name": "ETH", "szDecimals": 4, "maxLeverage": 25},
    ]
}
MIDS = {"BTC": "100000.0", "ETH": "4000.5"}
# The order book as the exchange gives it: the levels that buy, then the levels that sell, each from the best on.
BOOK = {
    "coin": "ETH",
    "time": 1_794_307_200_000,
    "levels": [
        [{"px": "4000.4", "sz": "1.5", "n": 2}, {"px": "4000.1", "sz": "3", "n": 1}],
        [{"px": "4000.6", "sz": "0.75", "n": 1}, {"px": "4001", "sz": "2", "n": 4}],
    ],
}
# Candles of one minute as the exchange gives them from 12:00:30 to 12:04:20: the one the first instant falls in comes
# with them, and so does the one still open.
NOON = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
NOON_MS = int(NOON.timestamp() * 1000)
MINUTE_MS = 60_000


def a_candle(minute: int, low: str, high: str) -> dict[str, object]:
    opens_at = NOON_MS + minute * MINUTE_MS
    return {
        "t": opens_at,
        "T": opens_at + MINUTE_MS - 1,
        "s": "BTC",
        "i": "1m",
        "l": low,
        "h": high,
        "c": low,
        "v": "1",
    }


HOUR_MS = 60 * MINUTE_MS
# The rates as Hyperliquid publishes them, a few milliseconds after each turn of the hour, the newest last.
FUNDING_HISTORY = [
    {"coin": "BTC", "fundingRate": "0.0000125", "premium": "-0.0003", "time": NOON_MS + HOUR_MS + 49},
    {"coin": "BTC", "fundingRate": "-0.0000031", "premium": "-0.0005", "time": NOON_MS + 2 * HOUR_MS + 12},
]

CANDLES = [
    a_candle(0, "89000.0", "90500.0"),
    a_candle(1, "89990.0", "90010.0"),
    a_candle(2, "89950.0", "90030.0"),
    a_candle(3, "89980.0", "90002.0"),
    a_candle(4, "80000.0", "99000.0"),
]
OK = {"status": "ok", "response": {"type": "default"}}
FILLED = {
    "status": "ok",
    "response": {
        "type": "order",
        "data": {"statuses": [{"filled": {"totalSz": "0.0003", "avgPx": "100010.0", "oid": OID}}]},
    },
}
FILLS = [
    {
        "coin": "BTC",
        "px": "100000.0",
        "sz": "0.0001",
        "oid": OID,
        "fee": "0.0045",
        "closedPnl": "0.0",
        "time": 1_794_307_200_000,
    },
    {
        "coin": "BTC",
        "px": "100015.0",
        "sz": "0.0002",
        "oid": OID,
        "fee": "0.009",
        "closedPnl": "0.25",
        "time": 1_794_307_200_400,
    },
    {"coin": "ETH", "px": "4000.0", "sz": "1.0", "oid": 1, "fee": "1.8", "closedPnl": "0.0", "time": 1_794_307_100_000},
]

STATE = {
    "assetPositions": [
        {
            "position": {
                "coin": "BTC",
                "szi": "-0.0003",
                "entryPx": "61000.5",
                "leverage": {"type": "cross", "value": 3},
            }
        },
        {"position": {"coin": "ETH", "szi": "1.25", "entryPx": "4000", "leverage": {"type": "cross", "value": 5}}},
        {"position": {"coin": "SOL", "szi": "0.0", "entryPx": "150", "leverage": {"type": "cross", "value": 2}}},
    ]
}


def answer(statuses: list[object]) -> object:
    return {"status": "ok", "response": {"type": "order", "data": {"statuses": statuses}}}


@dataclass
class FakeSdk(HyperliquidSdkAdapter):
    """Stands in for the official SDK: it records the calls and answers what the test decides."""

    order_answer: object = field(default_factory=lambda: FILLED)
    leverage_answer: object = field(default_factory=lambda: OK)
    limit_answer: object = field(default_factory=lambda: answer([{"resting": {"oid": OID}}]))
    cancel_answer: object = field(
        default_factory=lambda: {"status": "ok", "response": {"type": "cancel", "data": {"statuses": ["success"]}}}
    )
    fills: object = field(default_factory=lambda: FILLS)
    order_status: object = field(
        default_factory=lambda: {"status": "order", "order": {"order": {"oid": OID}, "status": "filled"}}
    )
    meta_answer: object = field(default_factory=lambda: META)
    book_answer: object = field(default_factory=lambda: BOOK)
    book_failure: Exception | None = None
    candles_answer: object = field(default_factory=lambda: CANDLES)
    funding_answer: object = field(default_factory=lambda: FUNDING_HISTORY)
    state: object = field(default_factory=lambda: STATE)
    failure: Exception | None = None
    calls: list[tuple[str, object]] = field(default_factory=list)

    def exchange(self, wallet: LocalAccount, base_url: str, account_address: str, timeout: float) -> FakeSdk:
        self.calls.append(("exchange", (wallet.address, base_url, account_address, timeout)))
        return self

    def info(self, base_url: str, timeout: float) -> FakeSdk:
        self.calls.append(("info", (base_url, timeout)))
        return self

    def _answer(self, name: str, arguments: object, value: object) -> object:
        self.calls.append((name, arguments))
        if self.failure is not None:
            raise self.failure
        return value

    def meta(self) -> object:
        return self._answer("meta", (), self.meta_answer)

    def all_mids(self) -> object:
        return self._answer("all_mids", (), MIDS)

    def l2_snapshot(self, name: str) -> object:
        if self.book_failure is not None:
            raise self.book_failure
        return self._answer("l2_snapshot", name, self.book_answer)

    def candles_snapshot(self, name: str, interval: str, start: int, end: int) -> object:
        return self._answer("candles_snapshot", (name, interval, start, end), self.candles_answer)

    def funding_history(self, name: str, start: int, end: int) -> object:
        return self._answer("funding_history", (name, start, end), self.funding_answer)

    def update_leverage(self, leverage: int, coin: str, is_cross: bool) -> object:
        return self._answer("update_leverage", (leverage, coin, is_cross), self.leverage_answer)

    def market_open(self, *arguments: object) -> object:
        *sent, cloid = arguments
        return self._answer("market_open", (*sent, str(cloid)), self.order_answer)

    def market_close(self, coin: str, size: float, px: None, slippage: float, cloid: object) -> object:
        return self._answer("market_close", (coin, size, px, slippage, str(cloid)), self.order_answer)

    def order(self, *arguments: object) -> object:
        *sent, cloid = arguments
        return self._answer("order", (*sent, str(cloid)), self.limit_answer)

    def cancel_by_cloid(self, name: str, cloid: object) -> object:
        return self._answer("cancel_by_cloid", (name, str(cloid)), self.cancel_answer)

    def user_fills(self, address: str) -> object:
        self.calls.append(("user_fills", address))
        return self.fills

    def user_state(self, address: str) -> object:
        return self._answer("user_state", address, self.state)

    def query_order_by_cloid(self, address: str, cloid: object) -> object:
        return self._answer("query_order_by_cloid", (address, str(cloid)), self.order_status)


BTC_MARKET = Market("BTC", max_leverage=40, size_decimals=5, mid_price=Decimal(100000), min_order_value=Decimal(10))


def an_order(*, reduce_only: bool = False) -> MarketOrder:
    return MarketOrder("BTC", Direction.SHORT, Decimal("0.0003"), Slippage.percent(Decimal(2)), reduce_only=reduce_only)


def adapter(sdk: FakeSdk) -> HyperliquidOrderExchangeAdapter:
    return HyperliquidOrderExchangeAdapter(BASE_URL, sdk)


def calls_named(sdk: FakeSdk, name: str) -> list[object]:
    return [arguments for called, arguments in sdk.calls if called == name]


def test_the_market_carries_leverage_size_decimals_and_mid_price() -> None:
    assert adapter(FakeSdk()).market("ETH") == Market(
        "ETH",
        25,
        4,
        Decimal("4000.5"),
        Decimal(10),
        price_significant_figures=5,
        price_decimals=2,
        taker_fee_rate=Decimal("0.00045"),
        maker_fee_rate=Decimal("0.00015"),
    )


@pytest.mark.parametrize(
    ("declared", "isolated_only"),
    [
        ({}, False),
        ({"onlyIsolated": False}, False),
        ({"onlyIsolated": True}, True),
        ({"marginMode": "strictIsolated"}, True),
        ({"marginMode": "noCross"}, True),
    ],
)
def test_the_market_says_whether_the_exchange_admits_the_asset_only_isolated(
    declared: dict[str, object], isolated_only: bool
) -> None:
    sdk = FakeSdk(meta_answer={"universe": [{"name": "ETH", "szDecimals": 4, "maxLeverage": 25, **declared}]})

    assert adapter(sdk).market("ETH").isolated_only is isolated_only


def test_an_asset_the_exchange_does_not_list_is_refused_as_unknown() -> None:
    with pytest.raises(ExchangeRejectedOrderError) as raised:
        adapter(FakeSdk()).market("DOGE")

    assert raised.value.exchange_message == "Unknown asset DOGE"


def test_metadata_of_unexpected_shape_are_unavailable() -> None:
    sdk = FakeSdk(meta_answer={"universe": [{"name": "BTC", "szDecimals": "five", "maxLeverage": 40}]})

    with pytest.raises(OrderExchangeUnavailableError):
        adapter(sdk).market("BTC")


def test_the_market_of_an_order_carries_the_order_book_of_the_asset() -> None:
    sdk = FakeSdk()

    market = adapter(sdk).order_market("ETH")

    assert market == replace(
        adapter(sdk).market("ETH"),
        depth=MarketDepth(
            bids=(DepthLevel(Decimal("4000.4"), Decimal("1.5")), DepthLevel(Decimal("4000.1"), Decimal(3))),
            asks=(DepthLevel(Decimal("4000.6"), Decimal("0.75")), DepthLevel(Decimal(4001), Decimal(2))),
        ),
    )
    assert calls_named(sdk, "l2_snapshot") == ["ETH"]


def test_the_market_read_without_an_order_never_asks_for_the_order_book() -> None:
    sdk = FakeSdk()

    market = adapter(sdk).market("ETH")

    assert market.depth is None
    assert calls_named(sdk, "l2_snapshot") == []


def test_an_empty_order_book_is_a_market_with_no_levels() -> None:
    market = adapter(FakeSdk(book_answer={"levels": [[], []]})).order_market("ETH")

    assert market.depth == MarketDepth((), ())


def test_the_order_book_of_an_asset_the_exchange_does_not_list_is_never_asked() -> None:
    sdk = FakeSdk()

    with pytest.raises(ExchangeRejectedOrderError):
        adapter(sdk).order_market("DOGE")

    assert calls_named(sdk, "l2_snapshot") == []


@pytest.mark.parametrize(
    "book",
    [
        None,
        {"levels": [[{"px": "4000.4", "sz": "1.5"}]]},
        {"levels": [[{"px": "4000.4"}], []]},
        {"levels": [[{"px": "caro", "sz": "1"}], []]},
        {"levels": [[{"px": "0", "sz": "1"}], []]},
        {"levels": [[{"px": "4000.1", "sz": "1"}, {"px": "4000.4", "sz": "1"}], []]},
    ],
    ids=["missing", "one-side", "no-size", "not-a-number", "no-price", "not-from-the-best"],
)
def test_an_order_book_of_unexpected_shape_is_unavailable(book: object) -> None:
    with pytest.raises(OrderExchangeUnavailableError):
        adapter(FakeSdk(book_answer=book)).order_market("ETH")


def test_an_asset_listed_after_the_metadata_the_client_keeps_has_no_order_book_yet() -> None:
    with pytest.raises(OrderExchangeUnavailableError):
        adapter(FakeSdk(book_failure=KeyError("ETH"))).order_market("ETH")


def test_an_order_book_the_exchange_does_not_give_in_time_is_unavailable() -> None:
    with pytest.raises(OrderExchangeUnavailableError):
        adapter(FakeSdk(failure=requests.ReadTimeout())).order_market("BTC")


def test_the_leverage_is_set_with_isolated_margin_and_the_wallet_of_the_access() -> None:
    sdk = FakeSdk()

    adapter(sdk).set_leverage(ACCESS, "BTC", 3, MarginMode.ISOLATED)

    assert calls_named(sdk, "update_leverage") == [(3, "BTC", False)]
    assert calls_named(sdk, "exchange") == [(WALLET.address, BASE_URL, ADDRESS, TIMEOUT_SECONDS)]


def test_cross_margin_is_asked_to_the_exchange_as_cross() -> None:
    sdk = FakeSdk()

    adapter(sdk).set_leverage(ACCESS, "BTC", 3, MarginMode.CROSS)

    assert calls_named(sdk, "update_leverage") == [(3, "BTC", True)]


def test_a_refused_leverage_keeps_the_message_of_the_exchange_without_the_address() -> None:
    sdk = FakeSdk(leverage_answer={"status": "err", "response": f"Invalid leverage for {ADDRESS.lower()}"})

    with pytest.raises(ExchangeRejectedOrderError) as raised:
        adapter(sdk).set_leverage(ACCESS, "BTC", 99, MarginMode.ISOLATED)

    assert raised.value.exchange_message == "Invalid leverage for ***"


def test_an_opening_order_is_sent_at_market_with_its_cloid_and_slippage() -> None:
    sdk = FakeSdk()
    order = an_order()

    adapter(sdk).place_market_order(ACCESS, order, BTC_MARKET)

    assert calls_named(sdk, "market_open") == [("BTC", False, 0.0003, None, 0.02, order.id.hex)]


def test_a_reduce_only_order_closes_the_position() -> None:
    sdk = FakeSdk()
    order = an_order(reduce_only=True)

    adapter(sdk).place_market_order(ACCESS, order, BTC_MARKET)

    assert calls_named(sdk, "market_close") == [("BTC", 0.0003, None, 0.02, order.id.hex)]
    assert calls_named(sdk, "market_open") == []


def test_the_execution_is_read_from_the_fills_of_the_order() -> None:
    execution = adapter(FakeSdk()).place_market_order(ACCESS, an_order(), BTC_MARKET)

    assert execution == Execution(
        filled_size=Decimal("0.0003"),
        average_price=Decimal(100010),
        fee=Decimal("0.0135"),
        realized_pnl=Decimal("0.25"),
        executed_at=datetime.fromtimestamp(1_794_307_200.4, UTC),
    )


def test_a_filled_order_without_fills_yet_is_not_acknowledged() -> None:
    with pytest.raises(OrderNotAcknowledgedError):
        adapter(FakeSdk(fills=[])).place_market_order(ACCESS, an_order(), BTC_MARKET)


@pytest.mark.parametrize(
    "message",
    ["Order could not immediately match against any resting orders. asset=0", "Order must have minimum value of $10."],
)
def test_an_order_refused_by_the_exchange_keeps_its_message(message: str) -> None:
    with pytest.raises(ExchangeRejectedOrderError) as raised:
        adapter(FakeSdk(order_answer=answer([{"error": message}]))).place_market_order(ACCESS, an_order(), BTC_MARKET)

    assert raised.value.exchange_message == message


def test_a_refusal_of_the_whole_request_keeps_its_message() -> None:
    sdk = FakeSdk(order_answer={"status": "err", "response": "Insufficient margin to place order."})

    with pytest.raises(ExchangeRejectedOrderError) as raised:
        adapter(sdk).place_market_order(ACCESS, an_order(), BTC_MARKET)

    assert raised.value.exchange_message == "Insufficient margin to place order."


@pytest.mark.parametrize("statuses", [[{"resting": {"oid": OID}}], [], [{"filled": {"oid": "x"}}]])
def test_an_order_answer_of_unexpected_shape_is_unavailable(statuses: list[object]) -> None:
    with pytest.raises(OrderExchangeUnavailableError):
        adapter(FakeSdk(order_answer=answer(statuses))).place_market_order(ACCESS, an_order(), BTC_MARKET)


def test_an_order_without_answer_in_time_is_not_acknowledged() -> None:
    with pytest.raises(OrderNotAcknowledgedError):
        adapter(FakeSdk(failure=requests.ReadTimeout())).place_market_order(ACCESS, an_order(), BTC_MARKET)


def test_a_timeout_outside_the_order_is_an_unavailable_exchange() -> None:
    with pytest.raises(OrderExchangeUnavailableError):
        adapter(FakeSdk(failure=requests.ReadTimeout())).market("BTC")


@pytest.mark.parametrize(
    "failure", [ServerError(502, "bad gateway"), requests.ConnectionError()], ids=["server-error", "connection"]
)
def test_a_fault_of_the_exchange_or_of_the_network_is_unavailable(failure: Exception) -> None:
    with pytest.raises(OrderExchangeUnavailableError):
        adapter(FakeSdk(failure=failure)).place_market_order(ACCESS, an_order(), BTC_MARKET)


def test_an_error_of_the_client_is_a_refusal_without_the_secret() -> None:
    failure = ClientError(422, None, f"bad signer {WALLET.key.hex()}", None)

    with pytest.raises(ExchangeRejectedOrderError) as raised:
        adapter(FakeSdk(failure=failure)).place_market_order(ACCESS, an_order(), BTC_MARKET)

    assert raised.value.exchange_message == "bad signer ***"


def test_a_rate_limit_of_the_exchange_keeps_its_code_in_the_cause() -> None:
    # ADR permanenza-decisa-dall-errore-base: the adapter only keeps the cause, the base error reads the 429 in it.
    with pytest.raises(ExchangeRejectedOrderError) as raised:
        adapter(FakeSdk(failure=ClientError(429, None, "null", None))).market("BTC")

    assert isinstance(raised.value.__cause__, ClientError)
    assert raised.value.__cause__.status_code == 429
    assert not raised.value.permanent


def test_an_invalid_key_is_refused_before_reaching_the_exchange() -> None:
    sdk = FakeSdk()

    with pytest.raises(ExchangeRejectedOrderError) as raised:
        adapter(sdk).place_market_order(
            TradingAccess("Hyperliquid", {"account_address": ADDRESS, "secret_key": "not-a-key"}),
            an_order(),
            BTC_MARKET,
        )

    assert raised.value.exchange_message == INVALID_KEY_MESSAGE
    assert calls_named(sdk, "market_open") == []


def test_an_order_is_looked_up_by_its_cloid_and_its_fills() -> None:
    sdk = FakeSdk()
    order = an_order()

    execution = adapter(sdk).find_order(ACCESS, order)

    assert calls_named(sdk, "query_order_by_cloid") == [(ADDRESS, order.id.hex)]
    assert execution is not None
    assert execution.filled_size == Decimal("0.0003")


def test_an_order_the_exchange_does_not_know_is_none() -> None:
    assert adapter(FakeSdk(order_status={"status": "unknownOid"})).find_order(ACCESS, an_order()) is None


def test_an_order_found_without_fills_is_none() -> None:
    sdk = FakeSdk(fills=[], order_status={"status": "order", "order": {"order": {"oid": OID}, "status": "canceled"}})

    assert adapter(sdk).find_order(ACCESS, an_order()) is None


def test_an_order_status_of_unexpected_shape_is_unavailable() -> None:
    with pytest.raises(OrderExchangeUnavailableError):
        adapter(FakeSdk(order_status={"status": "order"})).find_order(ACCESS, an_order())


def test_fills_of_unexpected_shape_are_unavailable() -> None:
    with pytest.raises(OrderExchangeUnavailableError):
        adapter(FakeSdk(fills=[{"oid": OID, "sz": "0.1"}])).place_market_order(ACCESS, an_order(), BTC_MARKET)


@pytest.mark.parametrize(("testnet", "url"), [(True, TESTNET_API_URL), (False, MAINNET_API_URL)])
def test_the_network_is_chosen_by_the_installation(testnet: bool, url: str) -> None:
    sdk = FakeSdk()

    HyperliquidOrderExchangeAdapter.for_network(testnet=testnet, sdk=sdk).market("BTC")

    assert calls_named(sdk, "info") == [(url, TIMEOUT_SECONDS)]


@pytest.mark.parametrize(
    ("coin", "expected"),
    [
        ("BTC", HeldPosition("BTC", Direction.SHORT, Decimal("0.0003"), 3, Decimal("61000.5"))),
        ("ETH", HeldPosition("ETH", Direction.LONG, Decimal("1.25"), 5, Decimal(4000))),
    ],
)
def test_the_position_is_read_from_the_state_of_the_account(coin: str, expected: HeldPosition) -> None:
    sdk = FakeSdk()

    assert adapter(sdk).position(ACCESS, coin) == expected
    assert calls_named(sdk, "user_state") == [ADDRESS]


@pytest.mark.parametrize("coin", ["SOL", "DOGE"])
def test_an_asset_without_size_or_not_held_has_no_position(coin: str) -> None:
    assert adapter(FakeSdk()).position(ACCESS, coin) is None


def test_a_state_of_unexpected_shape_is_unavailable() -> None:
    with pytest.raises(OrderExchangeUnavailableError):
        adapter(FakeSdk(state={"assetPositions": [{"position": {"coin": "BTC"}}]})).position(ACCESS, "BTC")


def test_a_fault_reading_the_position_is_unavailable() -> None:
    with pytest.raises(OrderExchangeUnavailableError):
        adapter(FakeSdk(failure=ServerError(500, "down"))).position(ACCESS, "BTC")


@pytest.mark.parametrize("missing", ["account_address", "secret_key"])
def test_an_access_without_a_field_of_the_exchange_is_refused_before_reaching_it(missing: str) -> None:
    sdk = FakeSdk()
    fields = {name: value for name, value in ACCESS.fields.items() if name != missing}

    with pytest.raises(ExchangeRejectedOrderError) as raised:
        adapter(sdk).place_market_order(TradingAccess("Hyperliquid", fields), an_order(), BTC_MARKET)

    assert raised.value.exchange_message == MISSING_FIELD_MESSAGE
    assert calls_named(sdk, "market_open") == []


CROSSED = "Post only order would have immediately matched, bbo was 99990@100010. asset=0"
GONE = "Order was never placed, already canceled, or filled."


def a_limit_order(*, reduce_only: bool = False) -> LimitOrder:
    return LimitOrder("BTC", Direction.LONG, Decimal("0.0003"), Decimal(99990), reduce_only=reduce_only)


def queried(status: str) -> object:
    return {"status": "order", "order": {"order": {"oid": OID}, "status": status}}


def test_a_limit_order_is_put_on_the_book_only_to_add_liquidity_with_its_price_and_its_cloid() -> None:
    sdk = FakeSdk()
    order = a_limit_order()

    adapter(sdk).place_limit_order(ACCESS, order, BTC_MARKET)

    assert calls_named(sdk, "order") == [("BTC", True, 0.0003, 99990.0, {"limit": {"tif": "Alo"}}, False, order.id.hex)]
    assert calls_named(sdk, "exchange") == [(WALLET.address, BASE_URL, ADDRESS, TIMEOUT_SECONDS)]


def test_a_limit_order_that_closes_sells_and_only_reduces_the_position() -> None:
    sdk = FakeSdk()
    order = a_limit_order(reduce_only=True)

    adapter(sdk).place_limit_order(ACCESS, order, BTC_MARKET)

    assert calls_named(sdk, "order") == [("BTC", False, 0.0003, 99990.0, {"limit": {"tif": "Alo"}}, True, order.id.hex)]


def test_a_limit_order_that_would_cross_the_book_is_refused_with_the_message_of_the_exchange() -> None:
    with pytest.raises(ExchangeRejectedOrderError) as raised:
        adapter(FakeSdk(limit_answer=answer([{"error": CROSSED}]))).place_limit_order(
            ACCESS, a_limit_order(), BTC_MARKET
        )

    assert raised.value.exchange_message == CROSSED


def test_a_limit_order_refused_as_a_whole_request_keeps_its_message() -> None:
    sdk = FakeSdk(limit_answer={"status": "err", "response": "Insufficient margin to place order."})

    with pytest.raises(ExchangeRejectedOrderError) as raised:
        adapter(sdk).place_limit_order(ACCESS, a_limit_order(), BTC_MARKET)

    assert raised.value.exchange_message == "Insufficient margin to place order."


@pytest.mark.parametrize("statuses", [[], [{"waitingForFill": {}}], ["success"]])
def test_a_limit_order_answer_of_unexpected_shape_is_unavailable(statuses: list[object]) -> None:
    with pytest.raises(OrderExchangeUnavailableError):
        adapter(FakeSdk(limit_answer=answer(statuses))).place_limit_order(ACCESS, a_limit_order(), BTC_MARKET)


def test_a_limit_order_without_answer_in_time_is_an_unavailable_exchange() -> None:
    with pytest.raises(OrderExchangeUnavailableError):
        adapter(FakeSdk(failure=requests.Timeout())).place_limit_order(ACCESS, a_limit_order(), BTC_MARKET)


def test_a_limit_order_still_on_the_book_without_fills_is_resting_with_nothing_executed() -> None:
    sdk = FakeSdk(fills=[], order_status=queried("open"))
    order = a_limit_order()

    state = adapter(sdk).limit_order_state(ACCESS, order)

    assert state == LimitOrderState(None, resting=True)
    assert calls_named(sdk, "query_order_by_cloid") == [(ADDRESS, order.id.hex)]


def test_a_limit_order_executed_in_part_is_resting_with_what_its_fills_say() -> None:
    state = adapter(FakeSdk(order_status=queried("open"))).limit_order_state(ACCESS, a_limit_order())

    assert state is not None
    assert state.resting
    assert state.execution is not None
    assert (state.execution.filled_size, state.execution.average_price, state.execution.fee) == (
        Decimal("0.0003"),
        Decimal(100010),
        Decimal("0.0135"),
    )


@pytest.mark.parametrize("status", ["filled", "canceled", "badAloPxRejected"])
def test_a_limit_order_no_longer_open_is_not_resting(status: str) -> None:
    state = adapter(FakeSdk(fills=[], order_status=queried(status))).limit_order_state(ACCESS, a_limit_order())

    assert state == LimitOrderState(None, resting=False)


def test_a_limit_order_the_exchange_does_not_know_has_no_state() -> None:
    sdk = FakeSdk(order_status={"status": "unknownOid"})

    assert adapter(sdk).limit_order_state(ACCESS, a_limit_order()) is None


@pytest.mark.parametrize("status", [{"status": "order"}, {"status": "order", "order": {"order": {"oid": OID}}}])
def test_a_limit_order_status_of_unexpected_shape_is_unavailable(status: object) -> None:
    with pytest.raises(OrderExchangeUnavailableError):
        adapter(FakeSdk(order_status=status)).limit_order_state(ACCESS, a_limit_order())


def test_a_limit_order_is_cancelled_by_its_cloid() -> None:
    sdk = FakeSdk()
    order = a_limit_order()

    adapter(sdk).cancel_limit_order(ACCESS, order)

    assert calls_named(sdk, "cancel_by_cloid") == [("BTC", order.id.hex)]


def test_a_limit_order_the_exchange_no_longer_has_counts_as_cancelled() -> None:
    gone = {"status": "ok", "response": {"type": "cancel", "data": {"statuses": [{"error": GONE}]}}}

    adapter(FakeSdk(cancel_answer=gone)).cancel_limit_order(ACCESS, a_limit_order())


def test_a_cancellation_refused_as_a_whole_request_keeps_its_message() -> None:
    sdk = FakeSdk(cancel_answer={"status": "err", "response": "User or API Wallet does not exist."})

    with pytest.raises(ExchangeRejectedOrderError) as raised:
        adapter(sdk).cancel_limit_order(ACCESS, a_limit_order())

    assert raised.value.exchange_message == "User or API Wallet does not exist."


def test_a_cancellation_the_exchange_does_not_answer_is_unavailable() -> None:
    with pytest.raises(OrderExchangeUnavailableError):
        adapter(FakeSdk(failure=ServerError(502, "bad gateway"))).cancel_limit_order(ACCESS, a_limit_order())


SINCE = NOON + timedelta(seconds=30)
NOW = NOON + timedelta(minutes=4, seconds=20)


def test_the_real_trades_are_the_whole_candles_of_one_minute_after_the_instant() -> None:
    # ADR ordini-a-limite-del-simulato-eseguiti-sugli-scambi-reali.
    sdk = FakeSdk()

    traded = adapter(sdk).traded_range("BTC", SINCE, NOW)

    assert traded == TradedRange(
        (
            TradedSpan(NOON + timedelta(minutes=1), Decimal("89990.0"), Decimal("90010.0")),
            TradedSpan(NOON + timedelta(minutes=2), Decimal("89950.0"), Decimal("90030.0")),
            TradedSpan(NOON + timedelta(minutes=3), Decimal("89980.0"), Decimal("90002.0")),
        ),
        NOON + timedelta(minutes=4),
    )
    assert calls_named(sdk, "candles_snapshot") == [("BTC", "1m", NOON_MS + 30_000, NOON_MS + 4 * MINUTE_MS + 20_000)]
    assert calls_named(sdk, "exchange") == []


def test_a_candle_that_opens_exactly_at_the_instant_counts_and_one_that_closes_exactly_now_is_whole() -> None:
    traded = adapter(FakeSdk()).traded_range("BTC", NOON, NOON + timedelta(minutes=1))

    assert traded == TradedRange(
        (TradedSpan(NOON, Decimal("89000.0"), Decimal("90500.0")),), NOON + timedelta(minutes=1)
    )


def test_without_a_whole_candle_after_the_instant_the_reading_is_complete_only_up_to_the_instant() -> None:
    traded = adapter(FakeSdk(candles_answer=CANDLES[:1])).traded_range("BTC", SINCE, NOW)

    assert traded == TradedRange((), SINCE)
    assert adapter(FakeSdk(candles_answer=[])).traded_range("BTC", SINCE, NOW) == TradedRange((), SINCE)


@pytest.mark.parametrize(
    "candles",
    [
        {"error": "unexpected"},
        [{"t": NOON_MS + MINUTE_MS, "T": NOON_MS + 2 * MINUTE_MS - 1, "h": "90010.0"}],
        [a_candle(1, "many", "90010.0")],
        [a_candle(1, "90020.0", "90010.0")],
    ],
)
def test_candles_of_unexpected_shape_are_trades_that_cannot_be_read(candles: object) -> None:
    with pytest.raises(OrderExchangeUnavailableError):
        adapter(FakeSdk(candles_answer=candles)).traded_range("BTC", SINCE, NOW)


@pytest.mark.parametrize(
    "failure", [ServerError(502, "bad gateway"), requests.Timeout(), requests.ConnectionError(), KeyError("DOGE")]
)
def test_trades_the_exchange_does_not_give_cannot_be_read(failure: Exception) -> None:
    with pytest.raises(OrderExchangeUnavailableError):
        adapter(FakeSdk(failure=failure)).traded_range("BTC", SINCE, NOW)


def test_a_refusal_of_the_exchange_for_the_trades_keeps_its_message() -> None:
    refusal = ClientError(422, None, "Failed to deserialize the JSON body", None)

    with pytest.raises(ExchangeRejectedOrderError) as raised:
        adapter(FakeSdk(failure=refusal)).traded_range("BTC", SINCE, NOW)

    assert raised.value.exchange_message == "Failed to deserialize the JSON body"


def test_the_real_trades_are_read_from_a_recorded_answer_of_the_public_mainnet() -> None:
    """ADR fonti-provate-su-risposte-registrate: the candles of one minute as Hyperliquid mainnet answered them once,
    with the candle the first instant falls in and the one still open at the instant of the request.
    """
    service = RecordedService("hyperliquid", "meta_mainnet", "candles_btc_1m_mainnet")
    since = datetime.fromtimestamp(1_796_995_170, UTC)
    now = datetime.fromtimestamp(1_796_995_494.123, UTC)
    recorded = HyperliquidOrderExchangeAdapter(MAINNET_API_URL, RecordedInfoSdk(service))

    traded = recorded.traded_range("BTC", since, now)

    assert [span.starts_at for span in traded.spans] == [
        datetime(2026, 12, 11, 13, minute, tzinfo=UTC) for minute in (20, 21, 22, 23)
    ]
    assert (min(span.low for span in traded.spans), max(span.high for span in traded.spans)) == (
        Decimal(46742),
        Decimal(46807),
    )
    assert traded.until == datetime(2026, 12, 11, 13, 24, tzinfo=UTC)
    assert traded.went_beyond(Decimal(46750), is_buy=True, since=since)
    assert not traded.went_beyond(Decimal(46807), is_buy=False, since=since)


FUNDING_SINCE = NOON + timedelta(minutes=20)
FUNDING_UNTIL = NOON + timedelta(hours=2, seconds=30)


def test_the_funding_rates_are_those_the_exchange_published_each_at_its_instant() -> None:
    # R6.3.5, ADR funding-orario-del-conto-simulato-dai-tassi-reali.
    sdk = FakeSdk()

    rates = adapter(sdk).hourly_rates("BTC", FUNDING_SINCE, FUNDING_UNTIL)

    assert rates == (
        HourlyFundingRate(NOON + timedelta(hours=1, milliseconds=49), Decimal("0.0000125")),
        HourlyFundingRate(NOON + timedelta(hours=2, milliseconds=12), Decimal("-0.0000031")),
    )
    assert calls_named(sdk, "funding_history") == [("BTC", NOON_MS + 20 * MINUTE_MS, NOON_MS + 2 * HOUR_MS + 30_000)]
    assert calls_named(sdk, "exchange") == []


def test_the_funding_rates_are_given_the_oldest_first_whatever_order_the_exchange_answers_in() -> None:
    rates = adapter(FakeSdk(funding_answer=FUNDING_HISTORY[::-1])).hourly_rates("BTC", FUNDING_SINCE, FUNDING_UNTIL)

    assert [rate.paid_at for rate in rates] == sorted(rate.paid_at for rate in rates)
    assert adapter(FakeSdk(funding_answer=[])).hourly_rates("BTC", FUNDING_SINCE, FUNDING_UNTIL) == ()


@pytest.mark.parametrize(
    "history",
    [
        {"error": "unexpected"},
        [{"coin": "BTC", "time": NOON_MS + HOUR_MS}],
        [{"coin": "BTC", "fundingRate": "many", "time": NOON_MS + HOUR_MS}],
        [{"coin": "BTC", "fundingRate": "0.0000125", "time": "noon"}],
    ],
)
def test_funding_rates_of_unexpected_shape_cannot_be_read(history: object) -> None:
    with pytest.raises(OrderExchangeUnavailableError):
        adapter(FakeSdk(funding_answer=history)).hourly_rates("BTC", FUNDING_SINCE, FUNDING_UNTIL)


@pytest.mark.parametrize(
    "failure", [ServerError(502, "bad gateway"), requests.Timeout(), requests.ConnectionError(), KeyError("DOGE")]
)
def test_funding_rates_the_exchange_does_not_give_cannot_be_read(failure: Exception) -> None:
    with pytest.raises(OrderExchangeUnavailableError):
        adapter(FakeSdk(failure=failure)).hourly_rates("BTC", FUNDING_SINCE, FUNDING_UNTIL)


def test_a_refusal_of_the_exchange_for_the_funding_rates_keeps_its_message() -> None:
    refusal = ClientError(422, None, "Failed to deserialize the JSON body", None)

    with pytest.raises(ExchangeRejectedOrderError) as raised:
        adapter(FakeSdk(failure=refusal)).hourly_rates("BTC", FUNDING_SINCE, FUNDING_UNTIL)

    assert raised.value.exchange_message == "Failed to deserialize the JSON body"


def test_the_funding_rates_are_read_from_a_recorded_answer_of_the_public_mainnet() -> None:
    """ADR fonti-provate-su-risposte-registrate: the hourly rates of BTC as Hyperliquid mainnet answered them once, for
    three hours and a half before the request.
    """
    service = RecordedService("hyperliquid", "meta_mainnet", "funding_history_btc_mainnet")
    since = datetime.fromtimestamp(1_797_173_008, UTC)
    until = datetime.fromtimestamp(1_797_185_608.123, UTC)
    recorded = HyperliquidOrderExchangeAdapter(MAINNET_API_URL, RecordedInfoSdk(service))

    rates = recorded.hourly_rates("BTC", since, until)

    assert [rate.paid_at.replace(microsecond=0) for rate in rates] == [
        datetime(2026, 12, 13, hour, tzinfo=UTC) for hour in (15, 16, 17, 18)
    ]
    assert [rate.rate for rate in rates] == [
        Decimal("-0.0000152416"),
        Decimal("-0.0000000387"),
        Decimal("-0.0000175459"),
        Decimal("-0.0000019706"),
    ]
