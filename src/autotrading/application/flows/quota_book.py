from collections.abc import Iterable
from uuid import UUID

from autotrading.application.flows.ports import FlowLedgerPort
from autotrading.application.flows.record_account_executions import (
    RecordAccountExecutionsCommand,
    RecordAccountExecutionsUseCase,
)
from autotrading.domain.flows.account_activity import AccountActivity, AccountPosition
from autotrading.domain.flows.asset_quota import QuotaBook
from autotrading.domain.flows.flow import Flow


def read_quota_book(
    flows: Iterable[Flow], ledger: FlowLedgerPort, account_id: UUID, activity: AccountActivity
) -> QuotaBook:
    """The quotas of an account as its flows read them now, valued at the market price (R1.1.10)."""
    book = held_quota_book(flows, ledger, account_id, activity.positions)
    return book.priced(activity.positions, activity.marks)


def held_quota_book(
    flows: Iterable[Flow], ledger: FlowLedgerPort, account_id: UUID, positions: Iterable[AccountPosition]
) -> QuotaBook:
    """The quotas of an account: those recorded, and those of an asset that became shared since the last recording,
    born of the positions the account has (ADR quote-dei-flussi-su-un-asset-condiviso).
    """
    of_account = tuple(flow for flow in flows if flow.belongs_to(account_id))
    book = QuotaBook.of(account_id, of_account, ledger.quotas_of(account_id))
    if not book.shared:
        return QuotaBook()
    if book.unborn:
        totals = ledger.totals_of(flow.id for flow in of_account)
        book = book.born({flow_id: total.positions for flow_id, total in totals.items()}, positions)
    return book


def recorded_quota_book(
    flows: tuple[Flow, ...],
    recording: RecordAccountExecutionsUseCase,
    ledger: FlowLedgerPort,
    shared_asset: tuple[UUID, str],
) -> QuotaBook | None:
    """The quotas of an account with what the exchange executed so far recorded first, for an order or a protection of
    one of its flows on the asset; None, with nothing read from the exchange, for an asset not shared.
    """
    account_id, asset = shared_asset
    if asset not in QuotaBook.of(account_id, flows, ledger.quotas_of(account_id)).shared:
        return None
    recording.execute(RecordAccountExecutionsCommand(account_id))
    book = QuotaBook.of(account_id, flows, ledger.quotas_of(account_id))
    return book if asset in book.shared else None
