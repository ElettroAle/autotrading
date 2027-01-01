from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID

from autotrading.domain.flows.account_activity import AccountActivity
from autotrading.domain.flows.asset_quota import QuotaBook
from autotrading.domain.flows.balance_comparison import BalanceComparison
from autotrading.domain.flows.closed_position import CloseReason
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.ledger import AccountLedger, LedgerEntry
from autotrading.domain.flows.reconciliation_alarm import ReconciliationAlarm
from autotrading.domain.flows.unattributable import UnattributableItem, UnattributableKind

ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class AccountReading:
    """What the last reconciliation of an account saw: when, the assets each flow had open (R1.6.2), the balance the
    next reading starts from and the comparison of the balance it made (R3.3.1).

    A reading saved before the balances were compared has no reference: the next one takes it from the exchange.
    """

    account_id: UUID
    read_at: datetime
    open_assets: Mapping[FlowId, frozenset[str]]
    reference_balance: Decimal | None = None
    comparison: BalanceComparison | None = None

    def due_for_reconciliation(self, now: datetime, interval: timedelta) -> bool:
        """Whether the periodic check reads the account now: only while its flows held open positions at this reading,
        and once the interval of the account has passed since (Bug 778, ADR
        riconciliazione-periodica-dei-conti-con-posizioni-aperte).
        """
        return any(self.open_assets.values()) and now - self.read_at >= interval

    def confirmed(self) -> AccountReading:
        """The user checked the account: the balance read becomes the reference of the next comparison (R3.3.1)."""
        if self.comparison is None:
            return self
        return replace(self, reference_balance=self.comparison.read)


@dataclass(frozen=True, slots=True)
class OutsideClosing:
    """A position of a flow gone from the exchange without an order of the flow, with the outcome read there and
    whether the exchange liquidated it.
    """

    flow_id: FlowId
    asset: str
    realized_pnl: Decimal
    fee: Decimal
    closed_at: datetime
    liquidation: bool = False

    @property
    def reason_told(self) -> CloseReason:
        """The reason the closing is told by: a liquidation is an event of its own (R3.5.1), while the history keeps
        every closing outside the platform, liquidations included, as such (R1.7.2).
        """
        return CloseReason.LIQUIDATION if self.liquidation else CloseReason.OUTSIDE_PLATFORM


@dataclass(frozen=True, slots=True)
class ProtectionClosing:
    """A position of a flow closed by its stop loss or take profit on the exchange, with the outcome read from the
    execution (R3.1.2, ADR chiusure-per-protezione-nello-storico).
    """

    flow_id: FlowId
    asset: str
    reason: CloseReason
    realized_pnl: Decimal
    fee: Decimal
    closed_at: datetime
    # Of the quota of a flow on a shared asset, whose other flows keep their protections; partial when a part of the
    # quota stays open (R1.1.10).
    of_quota: bool = False
    partial: bool = False


@dataclass(frozen=True, slots=True)
class AccountReconciliation:
    """What a reading of the account shows that no flow explains, compared with the previous reading (R1.6.2), and
    whether its balance is the one expected (R3.3.1).

    What is new are the executions the ledger has just recorded (ADR 0063). Without a previous reading, past executions
    and movements are the starting point, not something to report.
    A position of a flow gone since the previous reading is closed outside the platform unless an order of the platform
    executed on its asset, among the executions just recorded or the rows of the ledger after the previous reading,
    whoever recorded them: another reconciliation of the same account may have recorded the closing first (ADR
    chiusure-fuori-dalla-piattaforma-riconosciute-sulle-righe-del-registro).
    The expected balance is the reference of the previous reading plus the executions, fees and funding of the flows
    the ledger holds since then, whoever recorded them, and the deposits and withdrawals of the account it holds since
    then, each counted once (ADR saldo-atteso-dalle-righe-del-registro-dopo-la-lettura-precedente, ADR
    movimenti-del-conto-nel-registro-con-cursore). A deviation within the threshold is a change of the balance no flow
    explains, and the balance read becomes the reference; beyond it, an alarm, and the expected balance stays the
    reference until the user confirms.
    On a shared asset the positions of a flow are its quotas: a closing is seen on the quota, and a position of the
    account that is not the sum of the quotas is a case no flow explains (R1.1.10, ADR
    comandi-liquidazione-e-riconciliazione-sulle-quote).
    """

    items: tuple[UnattributableItem, ...]
    closed_outside: tuple[OutsideClosing, ...]
    reading: AccountReading
    open_assets: frozenset[str]
    closed_by_protection: tuple[ProtectionClosing, ...] = ()
    comparison: BalanceComparison | None = None
    alarm: ReconciliationAlarm | None = None

    @classmethod
    def of(  # noqa: PLR0913, PLR0917 - the readings a reconciliation compares and the threshold it compares with
        cls,
        account_id: UUID,
        flows_of_account: Iterable[Flow],
        activity: AccountActivity,
        previous: AccountReading | None,
        recorded: AccountLedger,
        ledger_since_previous: AccountLedger,
        threshold_percent: Decimal,
        book: QuotaBook | None = None,
    ) -> AccountReconciliation:
        quotas = book or QuotaBook()
        flows = [flow for flow in flows_of_account if flow.status != FlowStatus.ARCHIVED]
        new_entries = () if previous is None else recorded.entries
        known = _known_since(new_entries, ledger_since_previous)
        comparison = _comparison(previous, ledger_since_previous, activity)
        alarm = _alarm(account_id, comparison, threshold_percent)
        unmatched = quotas.unmatched(activity.positions)
        reading = AccountReading(
            account_id,
            activity.read_at,
            _open_assets_of(flows, activity, quotas),
            _next_reference(comparison, alarm, activity),
            comparison,
        )
        return cls(
            items=(
                *_unowned_positions(account_id, flows, activity),
                *_unmatched_positions(account_id, unmatched, activity.read_at),
                *_unknown_fills(account_id, new_entries, activity.read_at),
                *_balance_change(account_id, comparison, alarm),
            ),
            closed_outside=() if previous is None else _closed_outside(previous, reading, known, activity),
            reading=reading,
            open_assets=activity.open_assets | unmatched.keys(),
            closed_by_protection=()
            if previous is None
            else _closed_by_protection(previous, reading, new_entries, known),
            comparison=comparison,
            alarm=alarm,
        )


def _open_assets_of(flows: list[Flow], activity: AccountActivity, book: QuotaBook) -> dict[FlowId, frozenset[str]]:
    """The assets each flow has a position on: on the assets it has alone those of the account, on the shared ones
    those of its quotas."""
    alone = activity.open_assets - book.shared
    return {
        flow.id: alone.intersection(flow.configuration.assets)
        | {quota.asset for quota in book.quotas if quota.flow_id == flow.id}
        for flow in flows
    }


def _unmatched_positions(
    account_id: UUID, unmatched: Mapping[str, Decimal], read_at: datetime
) -> list[UnattributableItem]:
    return [
        UnattributableItem(account_id, UnattributableKind.POSITION, asset, asset, abs(difference), read_at)
        for asset, difference in sorted(unmatched.items())
    ]


def _unowned_positions(account_id: UUID, flows: list[Flow], activity: AccountActivity) -> list[UnattributableItem]:
    owned = {asset for flow in flows for asset in flow.configuration.assets}
    return [
        UnattributableItem(
            account_id, UnattributableKind.POSITION, position.asset, position.asset, position.size, activity.read_at
        )
        for position in activity.positions
        if position.asset not in owned
    ]


def _unknown_fills(account_id: UUID, entries: tuple[LedgerEntry, ...], read_at: datetime) -> list[UnattributableItem]:
    # An execution divided among quotas is one case, with the size of all its parts.
    sizes: dict[tuple[str, str], Decimal] = {}
    for entry in entries:
        if entry.platform_order:
            continue
        case = entry.execution.fill_id, entry.execution.asset
        sizes[case] = sizes.get(case, ZERO) + entry.execution.size
    return [
        UnattributableItem(account_id, UnattributableKind.FILL, fill_id, asset, abs(size), read_at)
        for (fill_id, asset), size in sizes.items()
    ]


def _read_balance(activity: AccountActivity) -> Decimal:
    return activity.balance - sum((position.unrealized_pnl for position in activity.positions), ZERO)


def _comparison(
    previous: AccountReading | None, ledger: AccountLedger, activity: AccountActivity
) -> BalanceComparison | None:
    if previous is None or previous.reference_balance is None:
        return None
    expected = previous.reference_balance + _explained(ledger, activity, previous.read_at)
    return BalanceComparison(expected, _read_balance(activity), activity.read_at)


def _explained(ledger: AccountLedger, activity: AccountActivity, since: datetime) -> Decimal:
    """What moved the balance since the last reading with a reason: the flows, and the movements of the account.

    A row not after the last reading was already in the balance read then, the reference now, even when the exchange
    published it later (ADR saldo-atteso-con-le-sole-righe-successive-alla-lettura-precedente). A row after this
    reading, recorded meanwhile by another path, is not in the balance read now: the next reading counts it.
    """
    executions = sum(
        (
            entry.execution.realized_pnl - entry.execution.fee
            for entry in ledger.entries
            if entry.flow_id is not None and since < entry.execution.executed_at <= activity.read_at
        ),
        ZERO,
    )
    funding = sum(
        (
            entry.payment.amount
            for entry in ledger.funding
            if entry.flow_id is not None and since < entry.payment.paid_at <= activity.read_at
        ),
        ZERO,
    )
    movements = sum(
        (movement.amount for movement in ledger.movements if since < movement.moved_at <= activity.read_at), ZERO
    )
    return executions + funding + movements


def _alarm(
    account_id: UUID, comparison: BalanceComparison | None, threshold_percent: Decimal
) -> ReconciliationAlarm | None:
    if comparison is None or not comparison.exceeds(threshold_percent):
        return None
    return ReconciliationAlarm.of(account_id, comparison)


def _next_reference(
    comparison: BalanceComparison | None, alarm: ReconciliationAlarm | None, activity: AccountActivity
) -> Decimal:
    if comparison is None:
        return _read_balance(activity)
    # Beyond the threshold the deviation stays until the user confirms, so every next reading sees it again.
    return comparison.expected if alarm is not None else comparison.read


def _balance_change(
    account_id: UUID, comparison: BalanceComparison | None, alarm: ReconciliationAlarm | None
) -> list[UnattributableItem]:
    if comparison is None or alarm is not None or comparison.difference == ZERO:
        return []
    # Each comparison is a case of its own: the moment of the reading tells one from the next.
    return [
        UnattributableItem(
            account_id,
            UnattributableKind.BALANCE_CHANGE,
            comparison.compared_at.isoformat(),
            None,
            comparison.difference,
            comparison.compared_at,
        )
    ]


def _known_since(new_entries: tuple[LedgerEntry, ...], ledger: AccountLedger) -> tuple[LedgerEntry, ...]:
    """The executions just recorded and the rows of the ledger after the previous reading, each once: a row of each
    flow for an execution divided among quotas."""
    recorded = {entry.execution.key for entry in new_entries}
    return (*new_entries, *(entry for entry in ledger.entries if entry.execution.key not in recorded))


def _closed_outside(
    previous: AccountReading,
    reading: AccountReading,
    entries: tuple[LedgerEntry, ...],
    activity: AccountActivity,
) -> tuple[OutsideClosing, ...]:
    # A closing by an order of the platform, the manual command and the protections included, is recorded by whoever
    # sent it, or as a closing by protection.
    return tuple(
        _outside_closing(flow_id, asset, entries, activity)
        for flow_id, asset in _gone(previous, reading)
        if not any(entry.execution.asset == asset and entry.platform_order for entry in _of(flow_id, entries))
    )


def _of(flow_id: FlowId, entries: tuple[LedgerEntry, ...]) -> tuple[LedgerEntry, ...]:
    """The executions of the flow and those of no flow: on a shared asset, not those of the other flows."""
    return tuple(entry for entry in entries if entry.flow_id in {None, flow_id})


def _gone(previous: AccountReading, reading: AccountReading) -> list[tuple[FlowId, str]]:
    """The positions of the flows open at the previous reading and no longer open now."""
    return [
        (flow_id, asset)
        for flow_id, assets in previous.open_assets.items()
        if flow_id in reading.open_assets
        for asset in sorted(assets - reading.open_assets[flow_id])
    ]


def _closed_by_protection(
    previous: AccountReading,
    reading: AccountReading,
    new_entries: tuple[LedgerEntry, ...],
    known: tuple[LedgerEntry, ...],
) -> tuple[ProtectionClosing, ...]:
    """On an asset a flow has alone, the positions gone with a protection among the executions just recorded; on a
    shared one, every protection of a quota executed since the previous reading, whoever recorded it, also one that
    leaves a part of the quota open.
    """
    alone = tuple(entry for entry in new_entries if entry.quota_pnl is None)
    gone = (_protection_closing(flow_id, asset, alone) for flow_id, asset in _gone(previous, reading))
    new_keys = {entry.execution.key for entry in new_entries}
    of_quotas = tuple(
        entry
        for entry in known
        if entry.quota_pnl is not None
        and entry.protection is not None
        and (entry.execution.key in new_keys or entry.execution.executed_at <= reading.read_at)
    )
    return tuple(closing for closing in gone if closing is not None) + _quota_protection_closings(reading, of_quotas)


def _quota_protection_closings(
    reading: AccountReading, entries: tuple[LedgerEntry, ...]
) -> tuple[ProtectionClosing, ...]:
    closings = []
    for flow_id, asset in dict.fromkeys(
        (entry.flow_id, entry.execution.asset) for entry in entries if entry.flow_id is not None
    ):
        closing = _protection_closing(flow_id, asset, _of(flow_id, entries))
        if closing is None:
            continue
        partial = asset in reading.open_assets.get(flow_id, frozenset())
        closings.append(replace(closing, of_quota=True, partial=partial))
    return tuple(closings)


def _protection_closing(flow_id: FlowId, asset: str, entries: tuple[LedgerEntry, ...]) -> ProtectionClosing | None:
    executed = [
        (entry, reason)
        for entry in entries
        if entry.execution.asset == asset and (reason := entry.protection) is not None
    ]
    if not executed:
        return None
    # The last protection executed closed what was left of the position.
    return ProtectionClosing(
        flow_id=flow_id,
        asset=asset,
        reason=executed[-1][1],
        realized_pnl=sum((entry.flow_pnl for entry, _ in executed), Decimal(0)),
        fee=sum((entry.execution.fee for entry, _ in executed), Decimal(0)),
        closed_at=max(entry.execution.executed_at for entry, _ in executed),
    )


def _outside_closing(
    flow_id: FlowId, asset: str, entries: tuple[LedgerEntry, ...], activity: AccountActivity
) -> OutsideClosing:
    outside = [entry for entry in _of(flow_id, entries) if entry.execution.asset == asset and not entry.platform_order]
    return OutsideClosing(
        flow_id=flow_id,
        asset=asset,
        realized_pnl=sum((entry.flow_pnl for entry in outside), Decimal(0)),
        fee=sum((entry.execution.fee for entry in outside), Decimal(0)),
        closed_at=max((entry.execution.executed_at for entry in outside), default=activity.read_at),
        liquidation=any(entry.execution.liquidation for entry in outside),
    )
