from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from autotrading.domain.errors import AutotradingError
from autotrading.domain.margin_mode import MarginMode
from autotrading.domain.orders.client_order_id import ClientOrderId
from autotrading.domain.orders.closing_share import WHOLE_POSITION, ClosingShare
from autotrading.domain.orders.execution import Execution
from autotrading.domain.orders.flow_order import FlowOpening
from autotrading.domain.orders.funding_rate import HourlyFundingRate
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.limit_order import LimitOrder, LimitOrderState
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.order import Order
from autotrading.domain.orders.order_outcome import OrderOutcome
from autotrading.domain.orders.placed_protection import PlacedProtection
from autotrading.domain.orders.protection_kind import ProtectionKind
from autotrading.domain.orders.protection_order import ActiveProtection, ProtectionOrder
from autotrading.domain.orders.sealed_access import SealedAccess
from autotrading.domain.orders.traded_range import TradedRange
from autotrading.domain.orders.trading_access import TradingAccess
from autotrading.domain.orders.waiting_order import WaitingOrder
from autotrading.domain.tenancy.tenant_id import TenantId
from autotrading.domain.tenancy.user_id import UserId


class OrderAccountPort(Protocol):
    """Bound to the tenant of the request: the accounts the orders are sent for."""

    def sealed_access(self, account_id: UUID) -> SealedAccess:
        """Raises OrderAccountNotFoundError for an account that does not exist or belongs to another tenant."""
        ...


class AccessOpenerPort(Protocol):
    """Opens sealed credentials with the private key only the worker holds (ADR 0007)."""

    def open_access(self, sealed: SealedAccess) -> TradingAccess:
        """Raises OrderCredentialsNotOpenedError when the sealed text names another tenant or account, or no key opens
        it.
        """
        ...


class MarketReaderPort(Protocol):
    """The market of an exchange, read without the access of any account (ADR
    exchange-simulato-con-porte-di-lettura-e-scrittura).

    Raises OrderExchangeUnavailableError when the exchange cannot be reached.
    """

    def market(self, coin: str) -> Market:
        """The rules of the asset and its current price. Raises ExchangeRejectedOrderError for an asset it does not
        trade.
        """
        ...

    def order_market(self, coin: str) -> Market:
        """The market of the asset with its order book read now, for an order about to be sent at the market price
        (ADR prezzo-di-esecuzione-del-simulato-dal-libro-ordini-reale). Raises as `market` does.
        """
        ...


class OrderExchangePort(Protocol):
    """The operations on an account of the exchange, with its access. Raises OrderExchangeUnavailableError when the
    exchange cannot be reached.
    """

    def position(self, access: TradingAccess, coin: str) -> HeldPosition | None:
        """The position open on the asset, or None when there is none."""
        ...

    def set_leverage(self, access: TradingAccess, coin: str, leverage: int, margin: MarginMode) -> None:
        """Sets the leverage of the asset with the given margin mode.

        Raises ExchangeRejectedOrderError when the exchange refuses the leverage or the margin mode.
        """
        ...

    def place_market_order(self, access: TradingAccess, order: MarketOrder, market: Market) -> Execution:
        """What the exchange executed, read from its fills; the market is the one the use case read just before.

        Raises ExchangeRejectedOrderError with the message of the exchange when nothing is executed, and
        OrderNotAcknowledgedError when the exchange does not confirm the order in time. Never retries.
        """
        ...

    def find_order(self, access: TradingAccess, order: MarketOrder) -> Execution | None:
        """The execution of an order looked up by its client order id, or None if the exchange has none."""
        ...

    def place_limit_order(self, access: TradingAccess, order: LimitOrder, market: Market) -> None:
        """Puts on the book an order that waits at its price and is executed only by who takes the liquidity it adds
        (R1.5.6); the market is the one the use case read, with its order book, to price the order (ADR
        ordini-a-limite-del-simulato-eseguiti-sugli-scambi-reali).

        Raises ExchangeRejectedOrderError with the message of the exchange when it refuses the order, also because its
        price would cross the book. Never retries.
        """
        ...

    def limit_order_state(self, access: TradingAccess, order: LimitOrder) -> LimitOrderState | None:
        """What the exchange executed so far of an order at limit looked up by its client order id, and whether the
        rest still waits on the book; None if the exchange does not know the order.
        """
        ...

    def cancel_limit_order(self, access: TradingAccess, order: LimitOrder) -> None:
        """Takes off the book what is left of an order at limit; an order the exchange no longer has counts as
        cancelled.
        """
        ...


class OrderClockPort(Protocol):
    def now(self) -> datetime:
        """The instant an order at limit is sent at: its wait expires from it (R1.5.6)."""
        ...


class WaitingOrderRepositoryPort(Protocol):
    """The orders at limit the platform has waiting on the exchange for the tenant, bound to it like every port of
    owned data (ADR ordine-a-limite-in-attesa-registrato-dalla-piattaforma).
    """

    def add(self, order: WaitingOrder) -> None: ...

    def of_account(self, account_id: UUID) -> tuple[WaitingOrder, ...]:
        """The orders waiting on the account, the first sent first."""
        ...

    def waiting_of_flow(self, flow_id: UUID) -> tuple[WaitingOrder, ...]:
        """The orders waiting for the flow, the first sent first."""
        ...

    def record_filled(self, order_id: ClientOrderId, filled_size: Decimal) -> None:
        """What the exchange executed of the order so far, read from it."""
        ...

    def follow_with(self, order_id: ClientOrderId, opening: FlowOpening) -> None:
        """The opening on the opposite side that follows the closing of a reversal once it is executed (ADR
        ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti).
        """
        ...

    def remove(self, order_id: ClientOrderId) -> None:
        """Forgets an order that waits no longer: concluded, or never accepted by the exchange."""
        ...


class WaitingOrdersExclusionPort(Protocol):
    """Holds an account while its waiting orders are followed, with the exclusion its reconciliations hold it with: who
    follows an order and the cycle that reconciles the account never work on it together (ADR
    ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti).
    """

    def hold(self, account_id: UUID) -> AbstractContextManager[None]:
        """Waits for whoever holds the account, then holds it until the block ends."""
        ...


class WaitingOrdersCancellationPort(Protocol):
    """Bound to the tenant of the request: asks the worker, the only service that holds the key, to cancel the orders at
    limit waiting on an asset of an account, with nothing sent to the market (R1.5.6, ADR
    ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti).
    """

    def cancel_on(self, account_id: UUID, asset: str) -> None:
        """Raises OrderWorkerUnavailableError when the worker cannot do it now."""
        ...


class OrderFlowNamePort(Protocol):
    """The name of a flow of the tenant, as the notices of its orders tell it; bound to the tenant like every port of
    owned data.
    """

    def flow_name(self, flow_id: UUID) -> str | None:
        """None for a flow the tenant does not have."""
        ...


class SendingRetryPort(Protocol):
    """Calls again, after a wait, what failed with a temporary error, in the cycle that sends the orders (ADR
    errori-temporanei-ritentati-in-ogni-passo-del-ciclo).
    """

    def run[T](self, call: Callable[[], T], failed: Callable[[int, AutotradingError], None]) -> T:
        """The answer of the first attempt that goes through; a permanent error at once, or the last temporary one
        when none goes through. Every failed attempt is told to `failed` with its number, the first being 1.
        """
        ...


class ProtectionExchangePort(Protocol):
    """Stop loss and take profit on the exchange, over the whole position of an asset (R3.1.2), or over the quantity
    the order names on a shared asset (R1.1.10).

    Raises OrderExchangeUnavailableError when the exchange cannot be reached.
    """

    def place(self, access: TradingAccess, order: ProtectionOrder) -> str:
        """The identifier the exchange gave the protection, waiting for its price.

        Raises ExchangeRejectedOrderError with the message of the exchange when it refuses it.
        """
        ...

    def find(self, access: TradingAccess, order: ProtectionOrder) -> str | None:
        """The identifier the exchange gave the protection with the client order id of the order, or None when it does
        not know it (ADR protezioni-ritentate-nel-ciclo).
        """
        ...

    def cancel(self, access: TradingAccess, asset: str, order_id: str) -> None:
        """Raises ExchangeRejectedOrderError when the exchange no longer has it: executed or cancelled already."""
        ...

    def active(self, access: TradingAccess, asset: str) -> tuple[ActiveProtection, ...]:
        """The protections waiting on the exchange for the position on the asset."""
        ...


@dataclass(frozen=True, slots=True)
class ExchangeConnection:
    """An exchange as the order use cases reach it: the reading of its market and the operations on an account
    (ADR exchange-simulato-con-porte-di-lettura-e-scrittura). The same adapter may realize them all.
    """

    market: MarketReaderPort
    account: OrderExchangePort
    protections: ProtectionExchangePort


class QuotaSharePort(Protocol):
    """The share of a flow on a shared asset of its account: its quota, signed, none when zero, with its entry price
    and leverage, and the lowest leverage among the flows that have the asset (R1.1.10).
    """

    @property
    def size(self) -> Decimal: ...

    @property
    def entry_price(self) -> Decimal: ...

    @property
    def leverage(self) -> int: ...

    @property
    def lowest_leverage(self) -> int: ...


class AssetSharePort(Protocol):
    """Bound to the tenant of the request: the quotas of the flows on the assets they share (R1.1.10, ADR
    aperture-e-chiusure-di-un-flusso-sulla-sua-quota).
    """

    def execute(self, account_id: UUID, flow_id: UUID, asset: str) -> QuotaSharePort | None:
        """The share of the flow, read with what the exchange executed so far; None for an asset the flow has alone."""
        ...


class AssetOrdersExclusionPort(Protocol):
    """Holds an asset of an account while an order of a flow is sent: two flows never send orders on it together
    (R1.1.10, ADR aperture-e-chiusure-di-un-flusso-sulla-sua-quota).
    """

    def hold(self, account_id: UUID, asset: str) -> AbstractContextManager[None]:
        """Waits for whoever holds the asset, then holds it until the block ends."""
        ...


class HeldQuotaPort(Protocol):
    """The quota of a flow on a shared asset, signed, with its entry price and leverage (R1.1.10)."""

    @property
    def flow_id(self) -> UUID: ...

    @property
    def size(self) -> Decimal: ...

    @property
    def entry_price(self) -> Decimal: ...

    @property
    def leverage(self) -> int: ...


class AssetQuotasPort(Protocol):
    """Bound to the tenant of the request: every quota of a shared asset of an account (R1.1.10, ADR
    stop-delle-quote-sull-exchange-e-sorvegliati).
    """

    def execute(self, account_id: UUID, asset: str) -> Sequence[HeldQuotaPort] | None:
        """The quotas, with what the exchange executed so far; None for an asset not shared."""
        ...


class OffsetClosingPort(Protocol):
    """What closing quotas that cancel each other out gave, without an order to the exchange (R1.1.10)."""

    @property
    def order_id(self) -> UUID: ...

    @property
    def size(self) -> Decimal: ...

    @property
    def realized_pnl(self) -> Decimal: ...

    @property
    def executed_at(self) -> datetime: ...


class OffsetQuotasClosingPort(Protocol):
    """Bound to the tenant of the request: closes in the ledger the fraction of the quotas of a shared asset of an
    account that cancel each other out, at the price given (R1.1.10, ADR
    comandi-liquidazione-e-riconciliazione-sulle-quote).
    """

    def execute(self, account_id: UUID, asset: str, fraction: Decimal, price: Decimal) -> OffsetClosingPort | None:
        """None without quotas that cancel each other out on the asset."""
        ...


class SharedAssetPort(Protocol):
    @property
    def account_id(self) -> UUID: ...

    @property
    def asset(self) -> str: ...


class SharedAssetsListPort(Protocol):
    """Bound to the tenant: the assets of its accounts with quotas of its flows."""

    def execute(self) -> Sequence[SharedAssetPort]: ...


class QuotaStopClosingPort(Protocol):
    """Records in the history of the flow the quota its stop loss or take profit closed while the platform watched it,
    and tells the user (R1.1.10, R1.7.2).
    """

    def execute(self, flow_id: UUID, asset: str, protection: str, fill: Execution) -> None:
        """The protection is the name of its kind; the fill has the PnL on the entry price of the quota."""
        ...


class TradedRangePort(Protocol):
    """The real trades of an asset, read without the access of any account (R6.3.4, ADR
    ordini-a-limite-del-simulato-eseguiti-sugli-scambi-reali).
    """

    def traded_range(self, coin: str, since: datetime, now: datetime) -> TradedRange:
        """The lowest and the highest price the asset traded at over the whole stretches of time that start at the
        instant or after it and are over now, and the instant up to which the reading is complete: the stretch the
        instant falls in is left out, as it does not tell the trades before the instant from those after it.

        Raises OrderExchangeUnavailableError when the trades cannot be read and ExchangeRejectedOrderError for an asset
        the exchange does not trade.
        """
        ...


class FundingRatePort(Protocol):
    """The funding rates the real market publishes every hour for each asset, read without the access of any account
    (R6.3.5, ADR funding-orario-del-conto-simulato-dai-tassi-reali).
    """

    def hourly_rates(self, coin: str, since: datetime, until: datetime) -> tuple[HourlyFundingRate, ...]:
        """The rates published for the asset from the instant up to the end, each with its instant, the oldest first.

        Raises OrderExchangeUnavailableError when the rates cannot be read and ExchangeRejectedOrderError for an asset
        the exchange does not trade.
        """
        ...


class SimulatedSettlementPort(Protocol):
    """The accounts of the tenant on the simulated exchange, settled on the real prices (R6.3.2), bound to the tenant
    like every port of owned data.
    """

    def watched_since(self) -> Mapping[str, datetime]:
        """The assets with an order at limit waiting, whatever account holds it, each with the oldest instant up to
        which its real trades were already looked at (R6.3.4).
        """
        ...

    def execute_waiting(self, ranges: Mapping[str, TradedRange]) -> int:
        """Executes the waiting orders the real trades given went beyond the price of, whole and at their price, and
        remembers for the others up to where the trades were looked at; how many it executed. The orders of an asset
        without trades given stay as they are (R6.3.4).
        """
        ...

    def open_coins(self) -> frozenset[str]:
        """The assets with a simulated position open, whatever account holds it."""
        ...

    def funding_due_since(self) -> Mapping[str, datetime]:
        """The assets with a simulated position open, whatever account holds it, each with the oldest last hour whose
        funding a position of it settled (R6.3.5).
        """
        ...

    def settle_funding(self, rates: Mapping[str, Sequence[HourlyFundingRate]], markets: Mapping[str, Market]) -> int:
        """Pays and receives the funding of every hour each position owes with a rate given, on its value at the price
        of the market given, in the virtual balance and in the history of the account; how many payments it made. A
        position whose asset has no rate due or no market given waits, from the same hour (R6.3.5).
        """
        ...

    def settle(self, markets: Mapping[str, Market]) -> int:
        """Closes the positions whose stop loss, take profit or liquidation the current markets reached, and shows the
        others at their price; how many it closed.
        """
        ...


class SimulatedTenantsPort(Protocol):
    """The tenants of the installation, each of which may hold accounts on the simulated exchange (R6.3.2)."""

    def tenant_ids(self) -> tuple[TenantId, ...]: ...


class ProtectionRepositoryPort(Protocol):
    """The protections the platform placed for the flows of the tenant, bound to it like every port of owned data."""

    def add(self, protection: PlacedProtection) -> None: ...

    def placed(self, account_id: UUID, asset: str) -> tuple[PlacedProtection, ...]:
        """The protections recorded for the position of the account on the asset: of every flow that has it."""
        ...

    def remove(
        self, account_id: UUID, asset: str, kind: ProtectionKind | None = None, flow_id: UUID | None = None
    ) -> None:
        """Forgets the protections of the position, or only the one of the kind when it is replaced (R3.1.3), or only
        those of the flow when it closes its quota of a shared asset (R1.1.10).
        """
        ...


class HeldFlowAssetsPort(Protocol):
    """The assets a flow holds a position on, on its account, whose protections waiting on the exchange the platform
    records when it has none recorded (R5.5.3).
    """

    @property
    def account_id(self) -> UUID: ...

    @property
    def flow_id(self) -> UUID: ...

    @property
    def assets(self) -> Sequence[str]: ...


class StopMovePort(Protocol):
    """The stop loss of the open position of a flow moved closer to the price between the cycles, with the default stop
    of the flow every stop stays within (R5.5.1).
    """

    @property
    def account_id(self) -> UUID: ...

    @property
    def flow_id(self) -> UUID: ...

    @property
    def asset(self) -> str: ...

    @property
    def stop(self) -> Decimal: ...

    @property
    def default_stop_loss_percent(self) -> Decimal: ...


class ProtectedPositionPort(Protocol):
    """The position of an account on an asset whose protections are left behind by its closing (R3.1.2). With a flow,
    only its protections are left behind: the quotas of the other flows stay open on the asset (R1.1.10).
    """

    @property
    def account_id(self) -> UUID: ...

    @property
    def asset(self) -> str: ...

    @property
    def flow_id(self) -> UUID | None: ...


class VerificationAssetPort(Protocol):
    """An asset of an account, as the procedure of verification asks about it (R0.4.1)."""

    @property
    def account_id(self) -> UUID: ...

    @property
    def coin(self) -> str: ...


class VerificationClosingPort(VerificationAssetPort, Protocol):
    """The position the procedure of verification closes, with the user who launched it (R0.4.1, ADR 0024)."""

    @property
    def user_id(self) -> UserId: ...


class VerificationOpeningPort(VerificationClosingPort, Protocol):
    """The position the procedure of verification opens, with the user who launched it (R0.4.1, ADR 0024)."""

    @property
    def side(self) -> str: ...

    @property
    def leverage(self) -> int: ...

    @property
    def value(self) -> Decimal: ...


class FlowPositionToClosePort(Protocol):
    """A position a flow asks to close: the whole position of its account on one asset (R1.1.5), for the flow that
    closes it (ADR chiusure-dei-flussi-con-il-flusso-nell-ordine)."""

    @property
    def account_id(self) -> UUID: ...

    @property
    def asset(self) -> str: ...

    @property
    def user_id(self) -> UserId: ...

    @property
    def flow_id(self) -> UUID: ...


class UniverseExitsPort(Protocol):
    """The assets that left the automatic universe of a flow in a cycle, as the flows context hands them over
    (R7.2.4)."""

    @property
    def account_id(self) -> UUID: ...

    @property
    def flow_id(self) -> UUID: ...

    @property
    def flow_name(self) -> str: ...

    @property
    def cycle(self) -> datetime: ...

    @property
    def assets(self) -> tuple[str, ...]: ...


class PositionClosingPort(Protocol):
    """Asks the worker, the only service holding the private key, to close a position of the tenant (ADR 0023).

    The closing order is the user's; it carries the flow it closes when a flow closes its position (stop, cash-out,
    emergency), none for a manual command (ADR chiusure-dei-flussi-con-il-flusso-nell-ordine). It takes the share of
    the position given, the whole of it unless a manual command asks for a part (R5.4.1).

    Raises OrderAccountNotFoundError, NoOpenPositionError, OrderExchangeUnavailableError, ClosingRefusedError when
    the part to close is worth less than the exchange minimum, and OrderWorkerUnavailableError when the worker cannot
    be reached or answers in an unexpected shape.
    """

    def close(
        self, account_id: UUID, coin: str, user_id: UserId, flow_id: UUID | None, share: ClosingShare = WHOLE_POSITION
    ) -> OrderOutcome: ...


class OrderRepositoryPort(Protocol):
    """The orders of the tenant, bound to it like every port of owned data."""

    def add(self, order: Order) -> None: ...


class OrderRejectedNoticePort(Protocol):
    def execute(self, flow_id: UUID, flow_name: str, message: str) -> None:
        """Tells the user the exchange refused an order of the flow, with its message (R1.8.2)."""
        ...


class PositionOpenedNoticePort(Protocol):
    def execute(  # noqa: PLR0913, PLR0917 - the flow, by its id and name, and the position it opened
        self,
        flow_id: UUID,
        flow_name: str,
        asset: str,
        direction: str,
        leverage: int,
        value: Decimal,
        shares: tuple[Decimal, Decimal, Decimal] | None = None,
    ) -> None:
        """Tells the user the flow opened a position, with the value the exchange executed (R1.8.2); for an order sent
        at limit, with its average price and what was executed at limit and at the market price (R1.5.6).
        """
        ...


class FlowClosingRecorderPort(Protocol):
    def execute(  # noqa: PLR0913 - the closing, the two marks of why it happened and how it was executed
        self,
        flow_id: UUID,
        cycle: datetime,
        asset: str,
        fill: Execution,
        *,
        unprotected: bool,
        reversing: bool,
        shares: tuple[Decimal, Decimal, Decimal] | None = None,
        universe_exit: bool = False,
    ) -> None:
        """Records in the history of the flow a position an order of its cycle closed (R1.7.2): unprotected when it
        closed because the exchange refused its stop loss (R3.1.2), reversing when the agent closed it to open the
        opposite side (R1.4.10), universe exit when its asset left the automatic universe of the flow (R7.2.4); for an
        order sent at limit, with what was executed at limit and at the market price (R1.5.6).
        """
        ...


class ManualClosingRecorderPort(Protocol):
    def execute(self, account_id: UUID, asset: str, fill: OrderOutcome) -> None:
        """Records in the history of the flow that trades the asset a position a user closed by hand (ADR 0061)."""
        ...


class ApprovedOrderPort(Protocol):
    """An order a cycle of a flow got through the risk check, as the flows context hands it over."""

    def order_with[T](
        self,
        opening: Callable[[str, str, Decimal, int, Decimal | None, Decimal | None], T],
        closing: Callable[[str, bool, Decimal], T],
        updating: Callable[[str, Decimal | None, Decimal | None, bool], T],
    ) -> T:
        """Builds the order with the opening (asset, side, value, leverage, stop and target of the exit plan), the
        closing (asset, whether it reverses the position, fraction of the position it takes) or the update of the exit
        plan (asset, new stop, new target, target removed) it needs.
        """
        ...


class CycleOrdersPort(Protocol):
    """The approved orders of one cycle of a flow, for the account of the flow."""

    @property
    def account_id(self) -> UUID: ...

    @property
    def flow_id(self) -> UUID: ...

    @property
    def flow_name(self) -> str: ...

    @property
    def planned_at(self) -> datetime: ...

    @property
    def orders(self) -> Sequence[ApprovedOrderPort]: ...

    @property
    def assets(self) -> Sequence[str]:
        """The assets of the flow: a position on one of them without a stop loss gets the default one (R3.1.2)."""
        ...

    @property
    def default_stop_loss_percent(self) -> Decimal: ...

    @property
    def default_take_profit_percent(self) -> Decimal | None: ...

    @property
    def limit_wait_minutes(self) -> int | None:
        """The minutes an opening or a closing of the agent waits at limit; None for a flow that sends at the market
        price (R1.5.6).
        """
        ...
