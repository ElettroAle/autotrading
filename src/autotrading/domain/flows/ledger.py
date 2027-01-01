from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from autotrading.domain.flows.asset_quota import AssetQuota, QuotaBook
from autotrading.domain.flows.closed_position import CloseReason
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_id import FlowId

ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class PlatformOrder:
    """An order the platform sent on the account: the flow that sent it, if any, whether the verification
    procedure sent it (R0.4.1), and the closing it makes when it is a protection of the flow (R3.1.2)."""

    flow_id: FlowId | None
    verification: bool = False
    protection: CloseReason | None = None
    # The leverage the order was sent with, the one of the quota it opens on a shared asset (R1.1.10).
    leverage: int | None = None


type PlatformOrders = Mapping[UUID, PlatformOrder]


class ExecutionKind(StrEnum):
    """Why an execution of the account belongs to a flow, or to none (ADR 0063)."""

    FLOW_ORDER = "ordine_flusso"
    LIQUIDATION = "liquidazione"
    # A closing of the whole account on a shared asset, divided among the quotas of its flows (R1.1.10).
    ACCOUNT_CLOSING = "chiusura_dal_conto"
    OUTSIDE_CLOSING = "chiusura_fuori"
    UNATTRIBUTED = "non_attribuita"


@dataclass(frozen=True, slots=True)
class Execution:
    """One execution of the account as the exchange reports it; sizes are signed, positive for a purchase."""

    fill_id: str
    exchange_order_id: str
    order_id: UUID | None
    asset: str
    size: Decimal
    price: Decimal
    fee: Decimal
    realized_pnl: Decimal
    start_position: Decimal
    liquidation: bool
    executed_at: datetime

    @property
    def key(self) -> tuple[str, str]:
        return self.fill_id, self.exchange_order_id


@dataclass(frozen=True, slots=True)
class FundingPayment:
    """A funding payment of an open position: positive when the account receives it."""

    asset: str
    amount: Decimal
    paid_at: datetime

    @property
    def key(self) -> tuple[str, datetime]:
        return self.asset, self.paid_at


@dataclass(frozen=True, slots=True)
class BalanceMovement:
    """A change of the balance the exchange records outside the executions: a deposit, a withdrawal, a transfer.

    It belongs to no flow: the ledger keeps it to explain the balance of the account (ADR
    movimenti-del-conto-nel-registro-con-cursore).
    """

    movement_id: str
    amount: Decimal
    moved_at: datetime

    @property
    def key(self) -> tuple[str, datetime]:
        # The exchange may give more than one movement the same identifier: the moment tells them apart.
        return self.movement_id, self.moved_at


@dataclass(frozen=True, slots=True)
class ExecutionsWindow:
    """What the exchange still holds of an account since a moment; incomplete when part of it is gone already."""

    executions: tuple[Execution, ...]
    funding: tuple[FundingPayment, ...]
    complete: bool
    movements: tuple[BalanceMovement, ...] = ()

    @property
    def order_ids(self) -> frozenset[UUID]:
        return frozenset(execution.order_id for execution in self.executions if execution.order_id is not None)


@dataclass(frozen=True, slots=True)
class LedgerKeys:
    """What of an account the ledger holds already: executions by fill and order, funding by asset and moment,
    movements by identifier and moment."""

    executions: frozenset[tuple[str, str]] = frozenset()
    funding: frozenset[tuple[str, datetime]] = frozenset()
    movements: frozenset[tuple[str, datetime]] = frozenset()

    def unknown_in(self, window: ExecutionsWindow) -> ExecutionsWindow:
        return replace(
            window,
            executions=tuple(execution for execution in window.executions if execution.key not in self.executions),
            funding=tuple(payment for payment in window.funding if payment.key not in self.funding),
            movements=tuple(movement for movement in window.movements if movement.key not in self.movements),
        )


@dataclass(frozen=True, slots=True)
class LedgerEntry:
    execution: Execution
    flow_id: FlowId | None
    kind: ExecutionKind
    platform_order: bool = False
    # The stop loss or take profit of the flow that executed, when the execution is one (R3.1.2).
    protection: CloseReason | None = None
    # The PnL on the entry price of the quota of the flow, on a shared asset: the exchange's is on the net position.
    quota_pnl: Decimal | None = None
    # The part of an execution on the account divided among the quotas of a shared asset, one entry for each flow.
    share: bool = False

    @property
    def flow_pnl(self) -> Decimal:
        """The PnL of the flow: on a shared asset that of its quota, otherwise the one of the exchange (R1.1.10)."""
        return self.execution.realized_pnl if self.quota_pnl is None else self.quota_pnl


@dataclass(frozen=True, slots=True)
class FundingEntry:
    payment: FundingPayment
    flow_id: FlowId | None
    # The part of a payment divided among the quotas of a shared asset, one entry for each flow (R1.1.10).
    share: bool = False


@dataclass(frozen=True, slots=True)
class QuotaChange:
    """The quotas of an account as they were recorded and as the new executions leave them."""

    before: tuple[AssetQuota, ...] = ()
    after: tuple[AssetQuota, ...] = ()

    @property
    def changed(self) -> bool:
        return frozenset(self.before) != frozenset(self.after)


@dataclass(frozen=True, slots=True)
class OffsetClosing:
    """The fraction of the quotas of an asset to close without an order, at the market price of now."""

    asset: str
    fraction: Decimal
    price: Decimal
    order_id: UUID
    at: datetime


@dataclass(frozen=True, slots=True)
class FlowTotals:
    """The running totals of a flow kept with its ledger: what the cycle reads instead of the executions (ADR 0063)."""

    flow_id: FlowId
    realized_pnl: Decimal = ZERO
    fees: Decimal = ZERO
    funding: Decimal = ZERO
    positions: Mapping[str, Decimal] = field(default_factory=lambda: frozendict({}))

    def expected(self, asset: str) -> Decimal:
        return self.positions.get(asset, ZERO)

    def with_execution(self, entry: LedgerEntry) -> FlowTotals:
        execution = entry.execution
        positions = {**self.positions, execution.asset: self.expected(execution.asset) + execution.size}
        return replace(
            self,
            realized_pnl=self.realized_pnl + entry.flow_pnl,
            fees=self.fees + execution.fee,
            positions=frozendict(positions),
        )

    def with_funding(self, payment: FundingPayment) -> FlowTotals:
        return replace(self, funding=self.funding + payment.amount)


@dataclass(frozen=True, slots=True)
class AccountLedger:
    """The new executions and funding of an account, each given to the flow it belongs to (ADR 0063), and the
    movements of its balance, which belong to no flow (ADR movimenti-del-conto-nel-registro-con-cursore).

    An order of the platform belongs to its flow; one sent for no flow (a manual command) belongs to the flow
    that owns the asset. Without an order of the platform, a liquidation and a closing of exactly the position the
    flow expects belong to that flow; anything else belongs to no flow.
    On a shared asset an order of a flow moves the quota of the flow, and the funding is divided among the quotas. An
    event of the whole account, a closing with an order of no flow or outside the platform and a liquidation, is
    divided among the quotas it closes (R1.1.10, ADR comandi-liquidazione-e-riconciliazione-sulle-quote).
    """

    entries: tuple[LedgerEntry, ...]
    funding: tuple[FundingEntry, ...]
    movements: tuple[BalanceMovement, ...] = ()
    quotas: QuotaChange = field(default_factory=QuotaChange)

    @classmethod
    def offsetting(cls, book: QuotaBook, closing: OffsetClosing, recorded: tuple[AssetQuota, ...]) -> AccountLedger:
        """The closing of quotas that cancel each other out, at the market price: nothing executes on the exchange,
        and each flow realizes the PnL of its quota (R1.1.10, ADR comandi-liquidazione-e-riconciliazione-sulle-quote).
        """
        entries = []
        for flow_id, size in book.offsetting_parts(closing.asset, closing.fraction):
            book, realized = book.filled(flow_id, closing.asset, size, closing.price)
            execution = Execution(
                fill_id=str(closing.order_id),
                exchange_order_id=str(closing.order_id),
                order_id=closing.order_id,
                asset=closing.asset,
                size=size,
                price=closing.price,
                fee=ZERO,
                realized_pnl=ZERO,
                start_position=ZERO,
                liquidation=False,
                executed_at=closing.at,
            )
            kind = ExecutionKind.ACCOUNT_CLOSING
            entries.append(LedgerEntry(execution, flow_id, kind, platform_order=True, quota_pnl=realized, share=True))
        return cls(tuple(entries), (), quotas=QuotaChange(recorded, book.quotas))

    def followed_by(self, later: AccountLedger) -> AccountLedger:
        """What two recordings of the account one after the other added to it."""
        return replace(
            self,
            entries=self.entries + later.entries,
            funding=self.funding + later.funding,
            movements=self.movements + later.movements,
        )

    @property
    def latest(self) -> datetime | None:
        instants = [entry.execution.executed_at for entry in self.entries]
        instants += [entry.payment.paid_at for entry in self.funding]
        instants += [movement.moved_at for movement in self.movements]
        return max(instants, default=None)

    @classmethod
    def attributed(
        cls,
        flows_of_account: Iterable[Flow],
        window: ExecutionsWindow,
        orders: PlatformOrders,
        totals: Mapping[FlowId, FlowTotals],
        book: QuotaBook | None = None,
    ) -> AccountLedger:
        attribution = _Attribution(_owners_of(flows_of_account), orders, dict(totals), book or QuotaBook())
        events: list[Execution | FundingPayment] = [*window.executions, *window.funding]
        for event in sorted(events, key=_instant_of):
            if isinstance(event, Execution):
                attribution.execution(event)
                continue
            attribution.payment(event)
        return cls(
            tuple(attribution.entries),
            tuple(attribution.funding),
            window.movements,
            QuotaChange(after=attribution.book.quotas),
        )


class _Attribution:
    """The events of an account given to its flows one after the other, as totals and quotas move with them."""

    def __init__(
        self,
        owners: Mapping[str, FlowId],
        orders: PlatformOrders,
        running: dict[FlowId, FlowTotals],
        book: QuotaBook,
    ) -> None:
        self._owners = {asset: owner for asset, owner in owners.items() if asset not in book.shared}
        self._orders = orders
        self._running = running
        self.book = book
        self.entries: list[LedgerEntry] = []
        self.funding: list[FundingEntry] = []

    def execution(self, execution: Execution) -> None:
        kind = self._closing_of_the_account(execution)
        if kind is None:
            self._entered(self._on_quota(_entry_of(execution, self._owners, self._orders, self._running)))
            return
        for entry in self._divided_among_quotas(execution, kind):
            self._entered(entry)

    def _entered(self, entry: LedgerEntry) -> None:
        self.entries.append(entry)
        if entry.flow_id is not None:
            self._running[entry.flow_id] = _totals(self._running, entry.flow_id).with_execution(entry)

    def _closing_of_the_account(self, execution: Execution) -> ExecutionKind | None:
        """What an execution on a shared asset is when it takes from every quota: the closing of the account, with an
        order of no flow, the liquidation or a closing outside the platform of the whole position; none otherwise.
        """
        net = self.book.net_of(execution.asset) if execution.asset in self.book.shared else ZERO
        if execution.size * net >= ZERO:
            return None
        sent = self._orders.get(execution.order_id) if execution.order_id is not None else None
        if sent is not None:
            of_no_flow = sent.flow_id is None and not sent.verification
            return ExecutionKind.ACCOUNT_CLOSING if of_no_flow else None
        if execution.liquidation:
            return ExecutionKind.LIQUIDATION
        return ExecutionKind.OUTSIDE_CLOSING if _closes_exactly(execution, net) else None

    def _divided_among_quotas(self, execution: Execution, kind: ExecutionKind) -> list[LedgerEntry]:
        """One entry for each quota: the size it loses and its part of the fee and of the PnL of the exchange, which
        add up to the execution; its own PnL on its entry price. The cost of a liquidation is of the quotas in the
        direction of the position.
        """
        asset = execution.asset
        of_direction = kind is ExecutionKind.LIQUIDATION
        fees = self.book.costs(asset, execution.fee, of_direction=of_direction)
        pnls = self.book.costs(asset, execution.realized_pnl, of_direction=of_direction)
        entries = []
        for flow_id, size in self.book.closing_parts(asset, execution.size):
            self.book, realized = self.book.filled(flow_id, asset, size, execution.price)
            part = replace(execution, size=size, fee=fees.get(flow_id, ZERO), realized_pnl=pnls.get(flow_id, ZERO))
            platform = kind is ExecutionKind.ACCOUNT_CLOSING
            entries.append(LedgerEntry(part, flow_id, kind, platform_order=platform, quota_pnl=realized, share=True))
        return entries

    def payment(self, payment: FundingPayment) -> None:
        shares = self.book.shares(payment.asset, payment.amount) if payment.asset in self.book.shared else ()
        if shares:
            for flow_id, amount in shares:
                self._paid(FundingEntry(replace(payment, amount=amount), flow_id, share=True))
            return
        self._paid(FundingEntry(payment, _holder_of(payment, self._owners, self._running)))

    def _paid(self, entry: FundingEntry) -> None:
        self.funding.append(entry)
        if entry.flow_id is not None:
            self._running[entry.flow_id] = _totals(self._running, entry.flow_id).with_funding(entry.payment)

    def _on_quota(self, entry: LedgerEntry) -> LedgerEntry:
        execution = entry.execution
        if entry.flow_id is None or execution.asset not in self.book.shared:
            return entry
        sent = self._orders.get(execution.order_id) if execution.order_id is not None else None
        self.book, realized = self.book.filled(
            entry.flow_id,
            execution.asset,
            execution.size,
            execution.price,
            None if sent is None else sent.leverage,
        )
        return replace(entry, quota_pnl=realized)


def _owners_of(flows: Iterable[Flow]) -> dict[str, FlowId]:
    # A shared asset has no single owner: the attribution leaves it out (R1.1.10).
    return {asset: flow.id for flow in flows if flow.status.holds_account for asset in flow.configuration.assets}


def _instant_of(event: Execution | FundingPayment) -> datetime:
    return event.executed_at if isinstance(event, Execution) else event.paid_at


def _entry_of(
    execution: Execution,
    owners: Mapping[str, FlowId],
    orders: PlatformOrders,
    running: Mapping[FlowId, FlowTotals],
) -> LedgerEntry:
    owner = owners.get(execution.asset)
    if execution.order_id is not None and execution.order_id in orders:
        sent = orders[execution.order_id]
        if sent.verification:
            # The verification procedure runs on its own, whatever flow trades the asset (Bug 165, ADR 0075).
            return LedgerEntry(execution, None, ExecutionKind.UNATTRIBUTED, platform_order=True)
        flow_id = sent.flow_id or owner
        kind = ExecutionKind.FLOW_ORDER if flow_id is not None else ExecutionKind.UNATTRIBUTED
        return LedgerEntry(execution, flow_id, kind, platform_order=True, protection=sent.protection)
    if owner is None:
        return LedgerEntry(execution, None, ExecutionKind.UNATTRIBUTED)
    if execution.liquidation:
        return LedgerEntry(execution, owner, ExecutionKind.LIQUIDATION)
    if _closes_exactly(execution, _totals(running, owner).expected(execution.asset)):
        return LedgerEntry(execution, owner, ExecutionKind.OUTSIDE_CLOSING)
    return LedgerEntry(execution, None, ExecutionKind.UNATTRIBUTED)


def _closes_exactly(execution: Execution, expected: Decimal) -> bool:
    return expected != ZERO and execution.start_position == expected and expected + execution.size == ZERO


def _totals(running: Mapping[FlowId, FlowTotals], flow_id: FlowId) -> FlowTotals:
    return running.get(flow_id) or FlowTotals(flow_id)


def _holder_of(
    payment: FundingPayment, owners: Mapping[str, FlowId], running: Mapping[FlowId, FlowTotals]
) -> FlowId | None:
    """Funding goes to the flow holding a position on the asset when it is paid; a position of no flow keeps it."""
    owner = owners.get(payment.asset)
    if owner is None or _totals(running, owner).expected(payment.asset) == ZERO:
        return None
    return owner
