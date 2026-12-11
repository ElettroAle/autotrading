import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from autotrading.application.orders.errors import ExchangeRejectedOrderError, OrderExchangeUnavailableError
from autotrading.application.orders.ports import (
    MarketReaderPort,
    SimulatedSettlementPort,
    SimulatedTenantsPort,
    TradedRangePort,
)
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.traded_range import TradedRange
from autotrading.domain.tenancy.tenant_id import TenantId

operations = logging.getLogger("autotrading.orders")


@dataclass(frozen=True, slots=True)
class SettleSimulatedPositionsCommand:
    """A round of the worker, at its instant: the simulated orders and positions of every tenant on the real market of
    now.
    """

    now: datetime


class SettleSimulatedPositionsUseCase:
    """Closes the simulated positions whose stop loss, take profit or liquidation the real prices reached, tenant by
    tenant, and shows the others at those prices (R6.3.2, ADR exchange-simulato-con-porte-di-lettura-e-scrittura).

    The market of each asset is read once per round, from the reading of the real market; an asset the real market no
    longer trades is left as it is.

    Before that, the same round executes the orders at limit a real trade went beyond the price of (R6.3.4, ADR
    ordini-a-limite-del-simulato-eseguiti-sugli-scambi-reali): the real trades of each asset with waiting orders are
    read once, from the oldest instant already looked at, and handed to the simulated exchange of every tenant. Trades
    that cannot be read leave the orders of the asset waiting, to be read again from the same instant at the next round.
    """

    def __init__(
        self,
        market: MarketReaderPort,
        trades: TradedRangePort,
        tenants: SimulatedTenantsPort,
        settlement_of: Callable[[TenantId], SimulatedSettlementPort],
    ) -> None:
        self._market = market
        self._trades = trades
        self._tenants = tenants
        self._settlement_of = settlement_of

    def execute(self, command: SettleSimulatedPositionsCommand) -> int:
        settlements = [self._settlement_of(tenant_id) for tenant_id in self._tenants.tenant_ids()]
        self._execute_waiting_orders(settlements, command.now)
        return self._settle_positions(settlements)

    def _execute_waiting_orders(self, settlements: Sequence[SimulatedSettlementPort], now: datetime) -> None:
        waiting = [(settlement, settlement.watched_since()) for settlement in settlements]
        ranges = self._ranges(_oldest([since for _, since in waiting]), now)
        executed = sum(settlement.execute_waiting(ranges) for settlement, since in waiting if since)
        if executed:
            operations.info("ordini a limite simulati eseguiti sugli scambi reali", extra={"orders": executed})

    def _ranges(self, since: Mapping[str, datetime], now: datetime) -> dict[str, TradedRange]:
        read = {coin: self._range(coin, since[coin], now) for coin in sorted(since)}
        return {coin: traded for coin, traded in read.items() if traded is not None}

    def _range(self, coin: str, since: datetime, now: datetime) -> TradedRange | None:
        try:
            return self._trades.traded_range(coin, since, now)
        except (OrderExchangeUnavailableError, ExchangeRejectedOrderError) as error:
            # The orders of the asset wait for the next round, which reads from the same instant; the other assets and
            # the positions are settled all the same.
            operations.warning("scambi reali non letti", extra={"asset": coin, "reason": str(error)})
            return None

    def _settle_positions(self, settlements: Sequence[SimulatedSettlementPort]) -> int:
        markets: dict[str, Market | None] = {}
        settled = sum(self._settled(settlement, markets) for settlement in settlements)
        if settled:
            operations.info("posizioni simulate chiuse sui prezzi reali", extra={"positions": settled})
        return settled

    def _settled(self, settlement: SimulatedSettlementPort, markets: dict[str, Market | None]) -> int:
        coins = settlement.open_coins()
        if not coins:
            return 0
        read = {coin: self._market_of(coin, markets) for coin in sorted(coins)}
        return settlement.settle({coin: market for coin, market in read.items() if market is not None})

    def _market_of(self, coin: str, markets: dict[str, Market | None]) -> Market | None:
        if coin not in markets:
            markets[coin] = self._read(coin)
        return markets[coin]

    def _read(self, coin: str) -> Market | None:
        try:
            return self._market.market(coin)
        except ExchangeRejectedOrderError:
            return None


def _oldest(watched: Sequence[Mapping[str, datetime]]) -> dict[str, datetime]:
    """The oldest instant already looked at of each asset, among the tenants."""
    oldest: dict[str, datetime] = {}
    for since in watched:
        for coin, instant in since.items():
            oldest[coin] = min(instant, oldest.get(coin, instant))
    return oldest
