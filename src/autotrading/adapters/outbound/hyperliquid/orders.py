from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from typing import TypedDict, cast

import requests
from eth_account import Account as EthereumAccount
from eth_account.signers.local import LocalAccount
from hyperliquid.exchange import Exchange
from hyperliquid.utils.constants import MAINNET_API_URL, TESTNET_API_URL
from hyperliquid.utils.error import ClientError, ServerError
from hyperliquid.utils.types import Cloid

from autotrading.adapters.outbound.hyperliquid.exchange import (
    ACCOUNT_ADDRESS,
    API_WALLET_KEY,
    INVALID_KEY_MESSAGE,
    MIN_ORDER_VALUE,
    MISSING_FIELD_MESSAGE,
    TIMEOUT_SECONDS,
    HyperliquidSdkAdapter,
)
from autotrading.adapters.outbound.hyperliquid.market_data import _Candle
from autotrading.adapters.outbound.hyperliquid.user_state import _ClearinghouseState
from autotrading.application.orders.errors import (
    ExchangeRejectedOrderError,
    OrderExchangeUnavailableError,
    OrderNotAcknowledgedError,
)
from autotrading.domain.margin_mode import MarginMode
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.errors import InvalidMarketDepthError, InvalidTradedRangeError
from autotrading.domain.orders.execution import Execution
from autotrading.domain.orders.funding_rate import HourlyFundingRate
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.limit_order import LimitOrder, LimitOrderState
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.market_depth import DepthLevel, MarketDepth
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.traded_range import TradedRange, TradedSpan
from autotrading.domain.orders.trading_access import TradingAccess

UNKNOWN_ASSET = "Unknown asset"
ISOLATED_ONLY_MARGIN_MODES = frozenset({"strictIsolated", "noCross"})
# A price of a perpetual has at most 5 significant figures, a whole price excepted, and at most 6 decimals less the
# decimals of the size of the asset (the tick of Hyperliquid).
PRICE_SIGNIFICANT_FIGURES = 5
MAX_PRICE_DECIMALS = 6
# The fee of an order at the market price on a perpetual for an account without volume discounts (base tier).
BASE_TAKER_FEE_RATE = Decimal("0.00045")
# The fee of an order that waits on the book of a perpetual and adds liquidity, for the same account (base tier).
BASE_MAKER_FEE_RATE = Decimal("0.00015")
SHAPE_ERRORS = (KeyError, TypeError, ValueError, IndexError, ArithmeticError)
# An order at limit that is executed only by who takes the liquidity it adds: the exchange refuses it when its price
# would match at once (R1.5.6).
ADD_LIQUIDITY_ONLY = "Alo"
# The status of an order still waiting on the book, among those the exchange tells of an order looked up.
OPEN = "open"
# The real trades are read from the candles of one minute, the finest the exchange keeps (ADR
# ordini-a-limite-del-simulato-eseguiti-sugli-scambi-reali).
ONE_MINUTE = "1m"
MILLISECONDS = 1000


class _Filled(TypedDict):
    oid: int


class _PlacedStatus(TypedDict, total=False):
    error: str
    filled: _Filled
    resting: _Filled


class _PlacedData(TypedDict):
    statuses: list[_PlacedStatus]


class _PlacedPayload(TypedDict):
    data: _PlacedData


class _PlacedResponse(TypedDict):
    """The answer to a placed order as Hyperliquid gives it; a wrong shape fails while it is read."""

    status: str
    response: _PlacedPayload


class _QueriedOrderId(TypedDict):
    oid: int


class _QueriedOrder(TypedDict):
    order: _QueriedOrderId
    status: str


class _QueriedStatus(TypedDict):
    """The answer to an order looked up by client order id."""

    status: str
    order: _QueriedOrder


class _OrderFill(TypedDict):
    oid: int
    sz: str
    px: str
    fee: str
    closedPnl: str
    time: int


class _PublishedRate(TypedDict):
    """A funding rate of an asset as Hyperliquid publishes it at the turn of an hour."""

    fundingRate: str
    time: int


class _BookLevel(TypedDict):
    px: str
    sz: str


class _OrderBook(TypedDict):
    """The order book of an asset: the levels that buy, then the levels that sell, each from the best on."""

    levels: list[list[_BookLevel]]


class HyperliquidOrderExchangeAdapter:
    """Orders on Hyperliquid with the official SDK: market orders within the slippage, each with its `cloid`.

    The outcome is computed from the fills of the order, never from what was asked (R0.3.4). No retries: an order
    the exchange does not confirm in 10 seconds is reported as not acknowledged, and looked up by `cloid` (R0.3.3).
    An order at limit goes on the book only to add liquidity, and is read and cancelled by its `cloid` (R1.5.6, ADR
    ordine-a-limite-in-attesa-registrato-dalla-piattaforma).

    The real trades of an asset are its public candles of one minute, read without credentials (R6.3.4, ADR
    ordini-a-limite-del-simulato-eseguiti-sugli-scambi-reali), and so are the funding rates it published every hour
    (R6.3.5, ADR funding-orario-del-conto-simulato-dai-tassi-reali).
    """

    def __init__(
        self, base_url: str, sdk: HyperliquidSdkAdapter | None = None, timeout: float = TIMEOUT_SECONDS
    ) -> None:
        self._base_url = base_url
        self._sdk = sdk or HyperliquidSdkAdapter()
        self._timeout = timeout

    @classmethod
    def for_network(cls, *, testnet: bool, sdk: HyperliquidSdkAdapter | None = None) -> HyperliquidOrderExchangeAdapter:
        return cls(TESTNET_API_URL if testnet else MAINNET_API_URL, sdk)

    @property
    def base_url(self) -> str:
        return self._base_url

    def market(self, coin: str) -> Market:
        with _translated(None):
            info = self._sdk.info(self._base_url, self._timeout)
            universe, mids = info.meta()["universe"], info.all_mids()
        return _market_of(coin, universe, mids)

    def order_market(self, coin: str) -> Market:
        market = self.market(coin)
        return replace(market, depth=_depth_of(self._order_book(coin)))

    def traded_range(self, coin: str, since: datetime, now: datetime) -> TradedRange:
        with _translated(None), _named_by_the_client():
            info = self._sdk.info(self._base_url, self._timeout)
            candles = info.candles_snapshot(coin, ONE_MINUTE, _milliseconds(since), _milliseconds(now))
        return _traded_range_of(candles, since, now)

    def hourly_rates(self, coin: str, since: datetime, until: datetime) -> tuple[HourlyFundingRate, ...]:
        # The exchange answers at most 500 rates, the oldest first: the hours after them are read from the last one
        # settled at the next round.
        with _translated(None), _named_by_the_client():
            info = self._sdk.info(self._base_url, self._timeout)
            history = info.funding_history(coin, _milliseconds(since), _milliseconds(until))
        return _rates_of(history)

    def position(self, access: TradingAccess, coin: str) -> HeldPosition | None:
        with _translated(access):
            state = self._sdk.info(self._base_url, self._timeout).user_state(_field(access, ACCOUNT_ADDRESS))
        return _held_position_of(state, coin)

    def set_leverage(self, access: TradingAccess, coin: str, leverage: int, margin: MarginMode) -> None:
        with _translated(access):
            response = self._exchange(access).update_leverage(leverage, coin, margin is MarginMode.CROSS)
        _require_ok(response, access)

    def place_market_order(
        self,
        access: TradingAccess,
        order: MarketOrder,
        market: Market,  # noqa: ARG002 - Hyperliquid prices the order on its own book, within the slippage
    ) -> Execution:
        with _translated(access, on_timeout=OrderNotAcknowledgedError):
            response = self._send(self._exchange(access), order)
        execution = self._execution(access, _filled_oid(response, access))
        if execution is None:
            # Filled but without fills yet: the outcome is not confirmed, so it is looked up like a silent order.
            raise OrderNotAcknowledgedError
        return execution

    def find_order(self, access: TradingAccess, order: MarketOrder) -> Execution | None:
        with _translated(access):
            status = self._sdk.info(self._base_url, self._timeout).query_order_by_cloid(
                _field(access, ACCOUNT_ADDRESS), _cloid_of(order)
            )
        oid = _oid_of(status)
        return None if oid is None else self._execution(access, oid)

    def place_limit_order(
        self,
        access: TradingAccess,
        order: LimitOrder,
        market: Market,  # noqa: ARG002 - Hyperliquid accepts or refuses the order on its own book
    ) -> None:
        with _translated(access):
            response = self._exchange(access).order(
                order.coin,
                order.is_buy,
                float(order.size),
                float(order.price),
                {"limit": {"tif": ADD_LIQUIDITY_ONLY}},
                order.reduce_only,
                _cloid_of(order),
            )
        _require_on_book(_placed_status(response, access))

    def limit_order_state(self, access: TradingAccess, order: LimitOrder) -> LimitOrderState | None:
        with _translated(access):
            status = self._sdk.info(self._base_url, self._timeout).query_order_by_cloid(
                _field(access, ACCOUNT_ADDRESS), _cloid_of(order)
            )
        oid = _oid_of(status)
        if oid is None:
            return None
        return LimitOrderState(self._execution(access, oid), resting=_is_open(status))

    def cancel_limit_order(self, access: TradingAccess, order: LimitOrder) -> None:
        with _translated(access):
            response = self._exchange(access).cancel_by_cloid(order.coin, _cloid_of(order))
        # The refusal of the cancellation of one order says the exchange no longer has it: nothing is left to cancel.
        _require_ok(response, access)

    def _order_book(self, coin: str) -> object:
        with _translated(None), _named_by_the_client():
            return self._sdk.info(self._base_url, self._timeout).l2_snapshot(coin)

    def _exchange(self, access: TradingAccess) -> Exchange:
        return self._sdk.exchange(_wallet_of(access), self._base_url, _field(access, ACCOUNT_ADDRESS), self._timeout)

    @staticmethod
    def _send(exchange: Exchange, order: MarketOrder) -> object:
        size, slippage, cloid = float(order.size), float(order.slippage.fraction), _cloid_of(order)
        if order.reduce_only:
            return exchange.market_close(order.coin, size, None, slippage, cloid)
        return exchange.market_open(order.coin, order.is_buy, size, None, slippage, cloid)

    def _execution(self, access: TradingAccess, oid: int) -> Execution | None:
        with _translated(access):
            fills = self._sdk.info(self._base_url, self._timeout).user_fills(_field(access, ACCOUNT_ADDRESS))
        return _execution_of(fills, oid)


@contextmanager
def _translated(
    access: TradingAccess | None, on_timeout: type[Exception] = OrderExchangeUnavailableError
) -> Iterator[None]:
    # No exception of the SDK or of the network leaves the adapter (rule layer-adapters). A reading of the market
    # carries no access, so there is nothing to redact.
    try:
        yield
    except ClientError as error:
        message = str(error.error_message)
        raise ExchangeRejectedOrderError(message if access is None else access.redact(message)) from error
    except requests.Timeout as error:
        raise on_timeout from error
    except (ServerError, requests.RequestException) as error:
        raise OrderExchangeUnavailableError from error


@contextmanager
def _named_by_the_client() -> Iterator[None]:
    try:
        yield
    except KeyError as error:
        # The client names an asset from the metadata it keeps, which may be older than a listing just read.
        raise OrderExchangeUnavailableError from error


def _field(access: TradingAccess, name: str) -> str:
    """A field the exchange needs; an access without it is refused before reaching the exchange."""
    found = access.fields.get(name)
    if found is None:
        raise ExchangeRejectedOrderError(MISSING_FIELD_MESSAGE)
    return found


def _wallet_of(access: TradingAccess) -> LocalAccount:
    try:
        wallet: LocalAccount = EthereumAccount.from_key(_field(access, API_WALLET_KEY))
    except ValueError as error:
        raise ExchangeRejectedOrderError(INVALID_KEY_MESSAGE) from error
    return wallet


def _cloid_of(order: MarketOrder | LimitOrder) -> Cloid:
    return Cloid.from_str(order.id.hex)


def _market_of(coin: str, universe: Sequence[Mapping[str, object]], mids: Mapping[str, object]) -> Market:
    asset = next((asset for asset in universe if asset.get("name") == coin), None)
    if asset is None or coin not in mids:
        message = f"{UNKNOWN_ASSET} {coin}"
        raise ExchangeRejectedOrderError(message)
    try:
        leverage, decimals = int(str(asset["maxLeverage"])), int(str(asset["szDecimals"]))
        return Market(
            coin,
            leverage,
            decimals,
            _decimal(mids[coin]),
            MIN_ORDER_VALUE,
            price_significant_figures=PRICE_SIGNIFICANT_FIGURES,
            price_decimals=MAX_PRICE_DECIMALS - decimals,
            taker_fee_rate=BASE_TAKER_FEE_RATE,
            maker_fee_rate=BASE_MAKER_FEE_RATE,
            isolated_only=_admits_isolated_only(asset),
        )
    except SHAPE_ERRORS as error:
        raise OrderExchangeUnavailableError from error


def _admits_isolated_only(asset: Mapping[str, object]) -> bool:
    """The universe marks the assets with no margin in common, by the old flag or by their margin mode (R6.3.6)."""
    return asset.get("onlyIsolated") is True or asset.get("marginMode") in ISOLATED_ONLY_MARGIN_MODES


def _depth_of(answer: object) -> MarketDepth:
    book = cast("_OrderBook", answer)
    try:
        bids, asks = book["levels"]
        return MarketDepth(_levels_of(bids), _levels_of(asks))
    except (*SHAPE_ERRORS, InvalidMarketDepthError) as error:
        raise OrderExchangeUnavailableError from error


def _levels_of(levels: Sequence[_BookLevel]) -> tuple[DepthLevel, ...]:
    return tuple(DepthLevel(_decimal(level["px"]), _decimal(level["sz"])) for level in levels)


def _traded_range_of(answer: object, since: datetime, now: datetime) -> TradedRange:
    """The candles that open at the instant or after it and are closed now: the one the instant falls in mixes the
    trades before it with those after, the one still open is not whole yet. The reading is complete up to where the last
    of them closes.
    """
    candles = cast("list[_Candle]", answer)
    try:
        whole = [candle for candle in candles if _opens_at(candle) >= since and _closes_at(candle) <= now]
        spans = tuple(TradedSpan(_opens_at(candle), _decimal(candle["l"]), _decimal(candle["h"])) for candle in whole)
        return TradedRange(spans, max((_closes_at(candle) for candle in whole), default=since))
    except (*SHAPE_ERRORS, InvalidTradedRangeError) as error:
        raise OrderExchangeUnavailableError from error


def _rates_of(answer: object) -> tuple[HourlyFundingRate, ...]:
    published = cast("list[_PublishedRate]", answer)
    try:
        rates = (
            HourlyFundingRate(
                datetime.fromtimestamp(int(rate["time"]) / MILLISECONDS, UTC), _decimal(rate["fundingRate"])
            )
            for rate in published
        )
        return tuple(sorted(rates, key=lambda rate: rate.paid_at))
    except SHAPE_ERRORS as error:
        raise OrderExchangeUnavailableError from error


def _opens_at(candle: _Candle) -> datetime:
    return datetime.fromtimestamp(int(candle["t"]) / MILLISECONDS, UTC)


def _closes_at(candle: _Candle) -> datetime:
    """The instant the next candle opens at: the exchange names the last millisecond of the candle."""
    return datetime.fromtimestamp((int(candle["T"]) + 1) / MILLISECONDS, UTC)


def _milliseconds(instant: datetime) -> int:
    return int(instant.timestamp() * MILLISECONDS)


def _held_position_of(answer: object, coin: str) -> HeldPosition | None:
    state = cast("_ClearinghouseState", answer)
    try:
        held = [entry["position"] for entry in state["assetPositions"] if entry["position"]["coin"] == coin]
        if not held or _decimal(held[0]["szi"]) == 0:
            return None
        size = _decimal(held[0]["szi"])
        direction = Direction.LONG if size > 0 else Direction.SHORT
        leverage, entry_price = int(held[0]["leverage"]["value"]), _decimal(held[0]["entryPx"])
        return HeldPosition(coin, direction, abs(size), leverage, entry_price)
    except SHAPE_ERRORS as error:
        raise OrderExchangeUnavailableError from error


def _require_ok(response: object, access: TradingAccess) -> None:
    if isinstance(response, Mapping) and response.get("status") == "ok":
        return
    message = response.get("response") if isinstance(response, Mapping) else response
    raise ExchangeRejectedOrderError(access.redact(str(message)))


def _placed_status(response: object, access: TradingAccess) -> _PlacedStatus:
    """What the exchange answered for the one order of a request; its refusal keeps the message of the exchange."""
    _require_ok(response, access)
    placed = cast("_PlacedResponse", response)
    try:
        status = placed["response"]["data"]["statuses"][0]
        if "error" in status:
            raise ExchangeRejectedOrderError(access.redact(str(status["error"])))
    except SHAPE_ERRORS as error:
        raise OrderExchangeUnavailableError from error
    return status


def _filled_oid(response: object, access: TradingAccess) -> int:
    status = _placed_status(response, access)
    try:
        return int(status["filled"]["oid"])
    except SHAPE_ERRORS as error:
        # A market order is immediate or cancel: it never rests, so any other answer is not one we understand.
        raise OrderExchangeUnavailableError from error


def _require_on_book(status: _PlacedStatus) -> None:
    """An order at limit the exchange accepted waits on its book; any other answer is not one we understand."""
    if "resting" not in status and "filled" not in status:
        raise OrderExchangeUnavailableError


def _is_open(answer: object) -> bool:
    status = cast("_QueriedStatus", answer)
    try:
        return status["order"]["status"] == OPEN
    except SHAPE_ERRORS as error:
        raise OrderExchangeUnavailableError from error


def _oid_of(answer: object) -> int | None:
    status = cast("_QueriedStatus", answer)
    try:
        if status["status"] != "order":
            return None
        return int(status["order"]["order"]["oid"])
    except SHAPE_ERRORS as error:
        raise OrderExchangeUnavailableError from error


def _execution_of(answer: object, oid: int) -> Execution | None:
    fills = cast("list[_OrderFill]", answer)
    try:
        own = [fill for fill in fills if int(fill["oid"]) == oid]
        if not own:
            return None
        size = sum((_decimal(fill["sz"]) for fill in own), Decimal(0))
        return Execution(
            filled_size=size,
            average_price=sum((_decimal(fill["px"]) * _decimal(fill["sz"]) for fill in own), Decimal(0)) / size,
            fee=sum((_decimal(fill["fee"]) for fill in own), Decimal(0)),
            realized_pnl=sum((_decimal(fill["closedPnl"]) for fill in own), Decimal(0)),
            executed_at=datetime.fromtimestamp(max(int(fill["time"]) for fill in own) / 1000, UTC),
        )
    except SHAPE_ERRORS as error:
        raise OrderExchangeUnavailableError from error


def _decimal(value: object) -> Decimal:
    return Decimal(str(value))
