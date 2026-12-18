import logging
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from autotrading.application.orders.errors import ExchangeRejectedOrderError, OrderExchangeUnavailableError
from autotrading.application.orders.ports import (
    FundingRatePort,
    MarketReaderPort,
    SimulatedSettlementPort,
    SimulatedTenantsPort,
    TradedRangePort,
)
from autotrading.domain.orders.funding_rate import hour_turned
from autotrading.domain.orders.market import Market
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

    Then, before the positions are settled, the same round pays and receives the funding of the hours that turned
    (R6.3.5, ADR funding-orario-del-conto-simulato-dai-tassi-reali): the real rates of each asset with positions open
    are read once, from the oldest hour still due among the tenants, only once an hour turned after it, and handed to
    the simulated exchange of every tenant with the market the positions are settled on. Rates that cannot be read
    leave the hours of the asset due, to be read again from the same hour at the next round.
    """

    def __init__(
        self,
        market: MarketReaderPort,
        trades: TradedRangePort,
        funding: FundingRatePort,
        tenants: SimulatedTenantsPort,
        settlement_of: Callable[[TenantId], SimulatedSettlementPort],
    ) -> None:
        self._market = market
        self._trades = trades
        self._funding = funding
        self._tenants = tenants
        self._settlement_of = settlement_of

    def execute(self, command: SettleSimulatedPositionsCommand) -> int:
        settlements = [self._settlement_of(tenant_id) for tenant_id in self._tenants.tenant_ids()]
        markets: dict[str, Market | None] = {}
        self._execute_waiting_orders(settlements, command.now)
        self._settle_funding(settlements, markets, command.now)
        return self._settle_positions(settlements, markets)

    def _execute_waiting_orders(self, settlements: Sequence[SimulatedSettlementPort], now: datetime) -> None:
        waiting = [(settlement, settlement.watched_since()) for settlement in settlements]
        ranges = _read_each(
            _oldest([since for _, since in waiting]),
            lambda coin, since: self._trades.traded_range(coin, since, now),
            "scambi reali non letti",
        )
        executed = sum(settlement.execute_waiting(ranges) for settlement, since in waiting if since)
        if executed:
            operations.info("ordini a limite simulati eseguiti sugli scambi reali", extra={"orders": executed})

    def _settle_funding(
        self, settlements: Sequence[SimulatedSettlementPort], markets: dict[str, Market | None], now: datetime
    ) -> None:
        due = _oldest([settlement.funding_due_since() for settlement in settlements])
        rates = _read_each(
            {coin: since for coin, since in due.items() if hour_turned(since, now)},
            lambda coin, since: self._funding.hourly_rates(coin, since, now),
            "tassi di funding reali non letti",
        )
        if not rates:
            return
        priced = self._markets_of(rates.keys(), markets)
        paid = sum(settlement.settle_funding(rates, priced) for settlement in settlements)
        if paid:
            operations.info("funding simulato regolato sui tassi reali", extra={"payments": paid})

    def _settle_positions(
        self, settlements: Sequence[SimulatedSettlementPort], markets: dict[str, Market | None]
    ) -> int:
        settled = sum(self._settled(settlement, markets) for settlement in settlements)
        if settled:
            operations.info("posizioni simulate chiuse sui prezzi reali", extra={"positions": settled})
        return settled

    def _settled(self, settlement: SimulatedSettlementPort, markets: dict[str, Market | None]) -> int:
        coins = settlement.open_coins()
        if not coins:
            return 0
        return settlement.settle(self._markets_of(coins, markets))

    def _markets_of(self, coins: Iterable[str], markets: dict[str, Market | None]) -> dict[str, Market]:
        """The markets of the assets the real market still trades, each read once per round."""
        read = {coin: self._market_of(coin, markets) for coin in sorted(coins)}
        return {coin: market for coin, market in read.items() if market is not None}

    def _market_of(self, coin: str, markets: dict[str, Market | None]) -> Market | None:
        if coin not in markets:
            markets[coin] = self._read(coin)
        return markets[coin]

    def _read(self, coin: str) -> Market | None:
        try:
            return self._market.market(coin)
        except ExchangeRejectedOrderError:
            return None


def _read_each[T](since: Mapping[str, datetime], read: Callable[[str, datetime], T], failure: str) -> dict[str, T]:
    """What the real market gives of each asset from its instant. An asset that cannot be read is left out: what waits
    on it waits for the next round, which reads from the same instant; the other assets and the positions are settled
    all the same.
    """
    readings: dict[str, T] = {}
    for coin in sorted(since):
        try:
            readings[coin] = read(coin, since[coin])
        except (OrderExchangeUnavailableError, ExchangeRejectedOrderError) as error:
            operations.warning(failure, extra={"asset": coin, "reason": str(error)})
    return readings


def _oldest(watched: Sequence[Mapping[str, datetime]]) -> dict[str, datetime]:
    """The oldest instant of each asset, among the tenants."""
    oldest: dict[str, datetime] = {}
    for since in watched:
        for coin, instant in since.items():
            oldest[coin] = min(instant, oldest.get(coin, instant))
    return oldest
