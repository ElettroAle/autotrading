"""The exchange of one trial in the memory of the process: the account of the domain on the past market downloaded for
the trial, translated to the ports of the cycle (ADR la-prova-esegue-il-grafo-del-ciclo-con-porte-simulate).
"""

from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID

from autotrading.application.flows.ports import TrialAccount
from autotrading.domain.errors import AutotradingError
from autotrading.domain.flows.account_activity import AccountPosition
from autotrading.domain.flows.closed_position import ClosedPosition, CloseReason, PositionEnd
from autotrading.domain.flows.cycle_order import CycleOrder
from autotrading.domain.flows.exit_plan import ExitPlan
from autotrading.domain.flows.flow_configuration import FlowConfiguration
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.risk_check import AssetLimits
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.flows.trailing_stop import TrailingStop
from autotrading.domain.flows.trial_history import HOUR, TrialAssetHistory, TrialHistory
from autotrading.domain.flows.trial_results import TrialExecution
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.funding_rate import HourlyFundingRate
from autotrading.domain.orders.limit_order import LimitPlacement
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.protection_request import ProtectionRequest
from autotrading.domain.orders.simulation.replay_account import (
    CandlePrices,
    ReplayAccount,
    ReplayCause,
    ReplayClosing,
    ReplayFill,
    with_past_book,
)
from autotrading.domain.orders.simulation.simulated_position import SimulatedPosition
from autotrading.domain.tenancy.tenant_id import TenantId

ZERO = Decimal(0)
EXECUTED, WAITING, REFUSED = "eseguito", "in attesa", "non eseguito"
NO_MARKET = "nessun prezzo dell'asset in quel momento"


class ProcessMemoryTrialExchangeAdapter:
    """The exchange of one trial: nothing leaves the process and nothing of any account is touched."""

    def __init__(
        self,
        account: ReplayAccount,
        history: TrialHistory,
        configuration: FlowConfiguration,
        subject: tuple[TenantId, FlowId],
        since: datetime,
    ) -> None:
        self._account = account
        self._history = history
        self._configuration = configuration
        self._tenant_id, self._flow_id = subject
        self._now = since
        self._cycle: datetime | None = None
        self._best: dict[str, Decimal] = {}
        self._invalidations: dict[str, str | None] = {}
        self._cycles_of_openings: dict[tuple[str, datetime], datetime | None] = {}
        # The price each order of a cycle was executed at, and the cycle of each opening still waiting at limit.
        self._prices: dict[tuple[datetime, str], Decimal] = {}
        self._waiting: dict[str, datetime] = {}

    def now(self) -> datetime:
        return self._now

    def advance(self, until: datetime) -> None:
        """Every hourly candle between the instant reached and the one given, asset by asset, then the orders at limit
        whose wait ended.
        """
        # Orders placed at the instant reached see the candle that opens there.
        opens = sorted(
            (candle.opened_at, asset.asset)
            for asset in self._history.assets.values()
            for candle in asset.between(self._now, until)
        )
        for opened_at, coin in opens:
            self._settle(self._history.assets[coin], opened_at)
        self._now = until
        for asset in self._history.assets.values():
            price = asset.next_open(until)
            if price is not None:
                self._account.expire(self._market(asset, price), until)

    def limits(self, asset: str) -> AssetLimits | None:
        known = self._history.of(asset)
        price = None if known is None else known.next_open(self._now)
        if known is None or price is None:
            return None
        return AssetLimits(known.rules.max_leverage, known.rules.min_order_value, price)

    def account(self) -> TrialAccount:
        virtual = self._account.account
        positions = tuple(self._position(held) for held in virtual.positions)
        return TrialAccount(
            virtual.balance,
            max(virtual.available_margin, ZERO),
            positions,
            self._account.realized_pnl,
            self._account.fees,
            self._account.funding,
            frozendict({position.asset: self._exit_plan(position.asset) for position in positions}),
        )

    def execute(
        self,
        flow_id: UUID,  # noqa: ARG002 - one exchange, one trial
        planned_at: datetime,
        orders: Sequence[CycleOrder],
    ) -> tuple[TrialExecution, ...]:
        """The closings first, then the updates, then the openings, as the orders of a cycle (R1.5.5)."""
        self._cycle = planned_at
        results: list[TrialExecution] = []
        builders = (self._opening, self._closing, self._updating)
        built = [order.outcome.order_with(*builders) for order in orders]
        for _, run in sorted(built, key=lambda each: each[0]):
            results.append(run())
        self._prices.update(
            {(planned_at, each.asset): each.price for each in results if each.status == EXECUTED and each.price}
        )
        return tuple(results)

    def executed_prices(self) -> Mapping[tuple[datetime, str], Decimal]:
        return frozendict(self._prices)

    def close_exits(self, assets: tuple[str, ...]) -> None:
        for coin in assets:
            market = self._market_now(coin)
            if market is not None:
                self._account.close(market, Decimal(1), self._now, CloseReason.UNIVERSE_EXIT.value)

    def closed(self) -> tuple[ClosedPosition, ...]:
        return tuple(self._closed_position(closing) for closing in self._account.closings)

    # The orders of the approved decisions, each with its rank in the sending order.

    def _opening(  # noqa: PLR0913, PLR0917 - the fields of an approved opening
        self, asset: str, side: str, value: Decimal, leverage: int, stop: Decimal | None, target: Decimal | None
    ) -> tuple[int, Callable[[], TrialExecution]]:
        protection = ProtectionRequest(
            stop, target, self._configuration.stop_loss_percent, self._configuration.take_profit_percent
        )
        return 2, lambda: self._attempt(
            asset, side, lambda market: self._open(market, Direction(side), value, leverage, protection)
        )

    def _closing(self, asset: str, reversing: bool, fraction: Decimal) -> tuple[int, Callable[[], TrialExecution]]:
        reason = CloseReason.REVERSAL if reversing else CloseReason.AGENT
        return 0, lambda: self._attempt(asset, "chiusura", lambda market: self._close(market, fraction, reason))

    def _updating(
        self, asset: str, stop: Decimal | None, target: Decimal | None, remove_target: bool
    ) -> tuple[int, Callable[[], TrialExecution]]:
        def update(market: Market) -> TrialExecution:
            held = self._account.position(asset)
            if held is None:
                return TrialExecution(asset, "aggiornamento", REFUSED, reason="nessuna posizione")
            current_stop, current_target = self._account.protection_levels(asset)
            kept_target = None if remove_target else target or current_target
            request = ProtectionRequest(stop or current_stop, kept_target, self._configuration.stop_loss_percent, None)
            self._account.protect(market, held.direction, request)
            return TrialExecution(asset, "aggiornamento", EXECUTED)

        return 1, lambda: self._attempt(asset, "aggiornamento", update)

    def _attempt(self, asset: str, action: str, run: Callable[[Market], TrialExecution]) -> TrialExecution:
        market = self._market_now(asset)
        if market is None:
            return TrialExecution(asset, action, REFUSED, reason=NO_MARKET)
        try:
            return run(market)
        except AutotradingError as error:
            # A refusal of the market is the outcome of the order: the next ones go on, as on the exchange (R0.3.4).
            return TrialExecution(asset, action, REFUSED, reason=str(error))

    def _open(
        self, market: Market, direction: Direction, value: Decimal, leverage: int, protection: ProtectionRequest
    ) -> TrialExecution:
        self._best.pop(market.coin, None)
        wait = self._configuration.limit_wait_minutes
        if wait is None:
            fill = self._account.open(market, direction, value, leverage, protection, self._now)
            self._remember(market.coin)
            return _executed(market.coin, direction.value, fill)
        order = LimitPlacement.opening(market.coin, direction, value).order_on(with_past_book(market))
        self._account.wait_at_limit(market, order, leverage, self._now, timedelta(minutes=wait), protection)
        if self._cycle is not None:
            self._waiting[market.coin] = self._cycle
        return TrialExecution(market.coin, direction.value, WAITING, order.size, order.price)

    def _close(self, market: Market, fraction: Decimal, reason: CloseReason) -> TrialExecution:
        wait = self._configuration.limit_wait_minutes
        held = self._account.account.position_of(market.coin)
        if held is None:
            return TrialExecution(market.coin, "chiusura", REFUSED, reason="nessuna posizione")
        if wait is None:
            fill = self._account.close(market, fraction, self._now, reason.value)
            if fill is None:
                return TrialExecution(market.coin, "chiusura", REFUSED, reason="nessuna posizione")
            return _executed(market.coin, "chiusura", fill)
        order = LimitPlacement.closing(held.held, self._account.part_of(market, fraction)).order_on(
            with_past_book(market)
        )
        self._account.wait_at_limit(market, order, held.leverage, self._now, timedelta(minutes=wait), tag=reason.value)
        return TrialExecution(market.coin, "chiusura", WAITING, order.size, order.price)

    # The market of the past.

    def _market_now(self, coin: str) -> Market | None:
        known = self._history.of(coin)
        price = None if known is None else known.next_open(self._now)
        return None if known is None or price is None else self._market(known, price)

    @staticmethod
    def _market(asset: TrialAssetHistory, price: Decimal) -> Market:
        rules = asset.rules
        return Market(
            asset.asset,
            rules.max_leverage,
            rules.size_decimals,
            price,
            rules.min_order_value,
            rules.price_significant_figures,
            rules.price_decimals,
            rules.taker_fee_rate,
            maker_fee_rate=rules.maker_fee_rate,
        )

    def _settle(self, asset: TrialAssetHistory, opened_at: datetime) -> None:
        [candle] = asset.between(opened_at, opened_at + timedelta.resolution)
        market = self._market(asset, candle.open)
        prices = CandlePrices(candle.opened_at, candle.open, candle.high, candle.low, candle.close)
        self._now = opened_at
        self._account.settle(market, prices, HOUR)
        self._filled(asset.asset)
        closed_at = opened_at + HOUR
        self._pay_funding(asset, self._market(asset, candle.close), closed_at)
        self._follow_price(market, candle.high, candle.low)

    def _pay_funding(self, asset: TrialAssetHistory, market: Market, until: datetime) -> None:
        held = self._account.account.position_of(asset.asset)
        if held is None:
            return
        rates = [HourlyFundingRate(each.paid_at, each.rate) for each in asset.funding_between(held.funded_until, until)]
        self._account.pay_funding(market, rates)

    def _follow_price(self, market: Market, high: Decimal, low: Decimal) -> None:
        """The stop that follows the price, moved at the end of each candle from the best price reached (R5.5.1)."""
        coin = market.coin
        held = self._account.account.position_of(coin)
        if held is None or not self._configuration.trailing_stop.active:
            return
        side = TradeSide(held.direction.value)
        price = high if side is TradeSide.LONG else low
        best = TrailingStop.best_price(side, self._best.get(coin), price)
        self._best[coin] = best
        in_force, _ = self._account.protection_levels(coin)
        moved = self._configuration.trailing_stop.moved_stop(side, held.entry_price, best, in_force)
        if moved is not None:
            self._account.move_stop(market, moved)

    # The account as the flows read it.

    def _remember(self, coin: str) -> None:
        held = self._account.position(coin)
        if held is not None:
            self._cycles_of_openings[coin, held.opened_at] = self._cycle

    def _filled(self, coin: str) -> None:
        """An opening that waited at limit and is now filled belongs to the cycle that sent it."""
        planned_at, held = self._waiting.get(coin), self._account.position(coin)
        if planned_at is None or held is None or held.opened_at < planned_at:
            return
        self._cycles_of_openings[coin, held.opened_at] = planned_at
        self._prices[planned_at, coin] = held.entry_price
        del self._waiting[coin]

    def _position(self, held: SimulatedPosition) -> AccountPosition:
        coin = held.coin
        asset = self._history.assets[coin]
        mark = asset.last_close(self._now) or held.entry_price
        return AccountPosition(
            coin,
            TradeSide(held.direction.value),
            held.size,
            held.margin,
            held.unrealized_pnl(mark),
            held.leverage,
            held.entry_price,
            mark,
        )

    def _exit_plan(self, coin: str) -> ExitPlan:
        stop, target = self._account.protection_levels(coin)
        return ExitPlan(target, stop)

    def _closed_position(self, closing: ReplayClosing) -> ClosedPosition:
        position = closing.position
        opened_cycle = self._cycles_of_openings.get((position.coin, position.opened_at))
        return ClosedPosition(
            self._tenant_id,
            self._flow_id,
            position.coin,
            TradeSide(position.direction.value),
            position.leverage,
            position.margin,
            PositionEnd(position.entry_price, position.opened_at, opened_cycle),
            PositionEnd(closing.exit_price, closing.closed_at),
            position.fees,
            _reason_of(closing),
            position.realized_pnl,
        )


def _reason_of(closing: ReplayClosing) -> CloseReason:
    if closing.cause is ReplayCause.STOP_LOSS:
        return CloseReason.STOP_LOSS
    if closing.cause is ReplayCause.TAKE_PROFIT:
        return CloseReason.TAKE_PROFIT
    if closing.cause is ReplayCause.LIQUIDATION:
        return CloseReason.LIQUIDATION
    return CloseReason(closing.tag or CloseReason.AGENT.value)


def _executed(coin: str, action: str, fill: ReplayFill) -> TrialExecution:
    return TrialExecution(coin, action, EXECUTED, fill.size, fill.price, fill.fee)
