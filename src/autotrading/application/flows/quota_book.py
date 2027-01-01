from collections.abc import Iterable
from uuid import UUID

from autotrading.application.flows.ports import FlowLedgerPort
from autotrading.domain.flows.account_activity import AccountPosition
from autotrading.domain.flows.asset_quota import QuotaBook
from autotrading.domain.flows.flow import Flow


def read_quota_book(
    flows: Iterable[Flow], ledger: FlowLedgerPort, account_id: UUID, positions: Iterable[AccountPosition]
) -> QuotaBook:
    """The quotas of an account as its flows read them now: those recorded, and those of an asset that became shared
    since the last recording. An account with no shared asset reads nothing of the quotas (R1.1.10, ADR
    quote-dei-flussi-su-un-asset-condiviso).
    """
    of_account = tuple(flow for flow in flows if flow.belongs_to(account_id))
    if not QuotaBook.of(account_id, of_account, ()).shared:
        return QuotaBook()
    book = QuotaBook.of(account_id, of_account, ledger.quotas_of(account_id))
    if not book.unborn:
        return book
    totals = ledger.totals_of(flow.id for flow in of_account)
    return book.born({flow_id: total.positions for flow_id, total in totals.items()}, positions)
